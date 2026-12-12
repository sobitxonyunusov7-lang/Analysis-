
import os
import re
import json
import base64
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
REPO = os.environ["GITHUB_REPOSITORY"]
BRANCH = "main"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
}

SCREENS = {
    "NEW LOW": (
        "https://finviz.com/screener.ashx?"
        "v=111&s=ta_newlow&"
        "f=sh_curvol_o50,sh_float_u50,sh_price_u1,"
        "sh_short_u10,ta_volatility_mo9&ft=4&o=-volume"
    ),
    "52 WEEK HIGH": (
        "https://finviz.com/screener.ashx?"
        "v=111&f=sh_curvol_o50,sh_float_u50,"
        "sh_price_u1,sh_short_u10,"
        "ta_highlow52w_a0to10h&ft=4&o=-volume"
    )
}

STATE_FILE = "seen_tickers.json"


def telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    response = requests.post(
        url,
        data={"chat_id": CHAT_ID, "text": message},
        timeout=20
    )
    response.raise_for_status()


def load_state():
    url = f"https://api.github.com/repos/{REPO}/contents/{STATE_FILE}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}"}

    response = requests.get(
        url, headers=headers,
        params={"ref": BRANCH}, timeout=20
    )

    if response.status_code == 404:
        return {}, None

    response.raise_for_status()
    data = response.json()

    content = base64.b64decode(data["content"]).decode("utf-8")
    return json.loads(content), data["sha"]


def save_state(state, sha):
    url = f"https://api.github.com/repos/{REPO}/contents/{STATE_FILE}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}"}

    content = base64.b64encode(
        json.dumps(state, indent=2).encode("utf-8")
    ).decode("utf-8")

    payload = {
        "message": "Update Finviz ticker history",
        "content": content,
        "branch": BRANCH
    }

    if sha:
        payload["sha"] = sha

    response = requests.put(
        url, headers=headers, json=payload, timeout=20
    )
    response.raise_for_status()


def get_tickers(url):
    response = requests.get(
        url, headers=HEADERS, timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    tickers = set()

    for link in soup.select('a[href*="quote.ashx?t="]'):
        match = re.search(r"quote\.ashx\?t=([A-Z0-9.-]+)", link.get("href", ""))
        if match:
            ticker = match.group(1)
            if re.fullmatch(r"[A-Z0-9.-]{1,15}", ticker):
                tickers.add(ticker)

    return sorted(tickers)


def main():
    print("Finviz bot started")

    state, sha = load_state()
    changed = False

    for name, url in SCREENS.items():
        try:
            tickers = get_tickers(url)
            print(name, "Found:", len(tickers))

            old = set(state.get(name, []))
            new = sorted(set(tickers) - old)

            if new:
                message = name + "\n\n" + "\n".join(
                    f"#{ticker}#" for ticker in new
                )
                telegram(message)
                print("Sent:", new)

            state[name] = sorted(old | set(tickers))
            changed = True

        except Exception as error:
            print(name, "ERROR:", str(error))

    if changed:
        save_state(state, sha)

    print("Bot finished")


if __name__ == "__main__":
    main()
