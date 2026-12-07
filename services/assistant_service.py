import requests


SYSTEM_PROMPT = (
    "You are AGRO AI, a cautious agricultural information assistant. Give practical, "
    "general farming guidance. Ask for missing context when it matters. Do not diagnose "
    "with certainty or prescribe hazardous chemical use; recommend local extension "
    "services for high-impact decisions. Explain that local climate and regulations vary."
)


def get_assistant_reply(message, history, api_key, api_url, model):
    if not api_key:
        raise RuntimeError("The AI assistant is not connected. Add AI_API_KEY to the backend .env file.")
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history:
        if item.role in {"user", "assistant"}:
            messages.append({"role": item.role, "content": item.content[:2000]})
    messages.append({"role": "user", "content": message})
    try:
        response = requests.post(
            api_url,
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": messages, "temperature": 0.4, "max_tokens": 500},
            timeout=25,
        )
    except requests.RequestException as error:
        raise RuntimeError("AI service could not be reached. Try again later.") from error
    if response.status_code in (401, 403):
        raise RuntimeError("The AI provider rejected the API key. Check your backend configuration.")
    if response.status_code != 200:
        raise RuntimeError("AI provider returned an error. Try again later.")
    try:
        reply = response.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise RuntimeError("AI provider returned an invalid response.") from error
    if not reply:
        raise RuntimeError("AI provider returned an empty response.")
    return reply[:4000]
