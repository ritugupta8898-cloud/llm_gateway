def evaluate_hardness(body: dict) -> int:
    messages = body.get("messages", [])
    score = 0
    total_chars = 0

    for msg in messages or []:
        content = msg.get("content", "")
        if isinstance(content, list):
            text = " ".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        elif isinstance(content, str):
            text = content
        else:
            text = ""

        lower = text.lower()
        total_chars += len(text)

        if "```" in text or "traceback" in lower or "exception" in lower:
            score += 3
        if any(k in lower for k in ("prove", "derive", "optimize", "complexity", "dynamic programming", "architecture")):
            score += 2
        if any(k in lower for k in ("step by step", "edge case", "json schema", "trade-off", "regex")):
            score += 1
        if len(messages) > 6:
            score += 1

    if total_chars > 2500:
        score += 3
    elif total_chars > 800:
        score += 2
    elif total_chars > 250:
        score += 1

    return score


def select_model(body: dict, threshold: int = 4) -> str:
    messages = body.get("messages", [])
    return "groq" if evaluate_hardness({"messages": messages}) >= threshold else "gemini"