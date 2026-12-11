#!/usr/bin/env python3
"""Update one Telegram build message; notification failures never fail a build."""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


TERMINAL = {"success", "fail", "cancel"}
STAGES = ("Persiapan", "Konfigurasi", "Kompilasi", "Pengemasan", "Publikasi")
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")


def clean(value, secrets=(), limit=1200, tail=False):
    value = ANSI.sub("", str(value)).replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value).strip()
    for secret in secrets:
        if secret:
            value = value.replace(secret, "[redacted]")
    # Telegram counts UTF-16 units. Clip before escaping to keep HTML intact.
    encoded = value.encode("utf-16-le")
    if len(encoded) <= limit * 2:
        return value
    if tail:
        return "…" + encoded[-(limit - 1) * 2 :].decode("utf-16-le", errors="ignore")
    return encoded[: (limit - 1) * 2].decode("utf-16-le", errors="ignore") + "…"


def render(mode, state, environ, now):
    secrets = [
        environ.get(key, "")
        for key in ("TELEGRAM_BOT_TOKEN", "GITHUB_TOKEN", "GH_TOKEN")
    ]

    def escaped(value, limit=1200, tail=False):
        return html.escape(clean(value, secrets, limit, tail))

    number = escaped(environ.get("GITHUB_RUN_NUMBER", "0"), 20)
    sha = escaped(environ.get("GITHUB_SHA", "")[:7], 7)
    repo = escaped(environ.get("GITHUB_REPOSITORY", "VoidX"), 100)
    branch = escaped(environ.get("GITHUB_REF_NAME", ""), 80)
    duration = max(0, int(now - float(state.get("started", now))))
    step = max(1, min(5, int(state.get("step", 1))))
    stage = escaped(state.get("stage", STAGES[step - 1]), 60)
    title = {
        "init": "⏳ Menyiapkan build",
        "running": "⚙️ Build berjalan",
        "success": "✅ Build berhasil",
        "fail": "❌ Build gagal",
        "cancel": "⏹ Build dibatalkan",
    }[mode]
    lines = [
        "<b>VoidX · Arch Linux Stable</b>",
        f"Build <code>#{number}</code> · <code>{sha}</code>",
        f"<code>{repo}</code> · <code>{branch}</code>",
        "",
        f"<b>{title}</b>",
    ]
    if mode == "success":
        lines.append(f"Kernel: <code>{escaped(state.get('kernel', ''), 120)}</code>")
        size = environ.get("VOIDX_PACKAGE_SIZE", "")
        if size:
            lines.append(f"Paket: <code>{escaped(size, 40)}</code>")
    else:
        progress = "●" * (step - 1) + "◉" + "○" * (5 - step)
        lines.extend([f"<code>{progress}</code>  {step}/5 · <b>{stage}</b>"])
    lines.append(f"Durasi: <code>{duration // 60:02d}m {duration % 60:02d}s</code>")
    detail = state.get("detail", "")
    if detail:
        limit = 900 if mode == "success" else 1100 if mode == "fail" else 240
        label = {"success": "Perubahan", "fail": "Ringkasan error"}.get(mode, "Detail")
        lines.extend([
            "", f"<b>{label}</b>",
            f"<pre>{escaped(detail, limit, tail=mode == 'fail')}</pre>",
        ])

    server = environ.get("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    run_id = environ.get("GITHUB_RUN_ID", "")
    buttons = []
    release = state.get("release_url", "")
    if mode == "success" and urllib.parse.urlsplit(release).scheme == "https":
        buttons.append({"text": "⬇ Download kernel", "url": release})
    if run_id and environ.get("GITHUB_REPOSITORY"):
        path = urllib.parse.quote(environ["GITHUB_REPOSITORY"], safe="/")
        url = f"{server}/{path}/actions/runs/{urllib.parse.quote(run_id, safe='')}"
        buttons.append({"text": "Lihat log build", "url": url})
    return {
        "text": "\n".join(lines),
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
        "reply_markup": {"inline_keyboard": [buttons] if buttons else []},
    }


def telegram_request(token, method, payload):
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            with error:
                return json.load(error)
        except (ValueError, OSError):
            return {}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        # Exceptions may contain the bot token in their request URL.
        return {}


def notify(mode, stage="", detail="", step=None, kernel="", release_url="", environ=None):
    environ = os.environ if environ is None else environ
    token = environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    now = time.time()
    default_directory = Path(environ.get("RUNNER_TEMP", "/tmp")) / "voidx-telegram"
    directory = Path(environ.get("TG_STATUS_DIR", str(default_directory)))
    path = directory / "state.json"
    try:
        state = json.loads(path.read_text())
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    if mode == "init":
        state = {"started": now, "step": 1, "stage": STAGES[0]}
    elif state.get("status") in TERMINAL:
        return
    state.setdefault("started", now)
    secrets = [
        environ.get(key, "")
        for key in ("TELEGRAM_BOT_TOKEN", "GITHUB_TOKEN", "GH_TOKEN")
    ]
    if step is not None:
        state["step"] = step
    if stage:
        state["stage"] = clean(stage, secrets, 60)
    if detail:
        state["detail"] = clean(detail, secrets, 1200, tail=mode == "fail")
    elif mode in ("init", "cancel"):
        state["detail"] = (
            "Menyiapkan toolchain dan cache." if mode == "init"
            else "Workflow dihentikan sebelum selesai."
        )
    elif mode == "fail" and state.get("status") != "fail_pending":
        state["detail"] = "Tahap ini berhenti. Buka log build untuk rincian error."
    if mode == "success":
        state.update(
            kernel=clean(kernel, secrets, 120),
            release_url=release_url,
            detail=clean(
                detail or "Paket kernel dan konfigurasi akhir tersedia di release.",
                secrets, 900,
            ),
        )

    directory.mkdir(parents=True, exist_ok=True)
    if mode == "running" and now < state.get("retry_at", 0):
        path.write_text(json.dumps(state))
        return
    payload = {"chat_id": chat_id, **render(mode, state, environ, now)}
    message_id = state.get("message_id")
    if message_id:
        payload["message_id"] = message_id
    method = "editMessageText" if message_id else "sendMessage"
    response = telegram_request(token, method, payload)
    description = response.get("description", "").lower()
    if message_id and response.get("error_code") == 400 and (
        "message to edit not found" in description
        or "message can't be edited" in description
    ):
        payload.pop("message_id")
        response = telegram_request(token, "sendMessage", payload)
    if response.get("ok") or "message is not modified" in description:
        result = response.get("result", {})
        if isinstance(result, dict) and result.get("message_id"):
            state["message_id"] = result["message_id"]
        state["status"] = mode
        state.pop("retry_at", None)
    else:
        if mode == "fail":
            state["status"] = "fail_pending"
        if response.get("error_code") == 429:
            delay = int(response.get("parameters", {}).get("retry_after", 30))
            state["retry_at"] = now + max(1, delay)
        print(
            "::warning::Telegram status could not be updated. "
            "Build results remain available in Actions.", file=sys.stderr,
        )
    path.write_text(json.dumps(state))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("init", "running", "success", "fail", "cancel"))
    parser.add_argument("first", nargs="?", default="")
    parser.add_argument("second", nargs="?", default="")
    parser.add_argument("notes", nargs="?", default="")
    parser.add_argument("--step", type=int, choices=range(1, 6))
    args = parser.parse_args()
    try:
        if args.mode == "success":
            notify(
                args.mode, detail=args.notes,
                kernel=args.first, release_url=args.second,
            )
        else:
            notify(args.mode, stage=args.first, detail=args.second, step=args.step)
    except Exception:
        print(
            "::warning::Telegram status unavailable. Check Actions for the build result.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
