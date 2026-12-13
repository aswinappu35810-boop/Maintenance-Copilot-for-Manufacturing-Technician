"""Checks that your LLM API key works, with one tiny request.

Uses the LLM chosen in .env (LLM_PROVIDER=gemini or claude).
Run:  python check_key.py
It never prints the key itself.
"""
import os

from answer import model_name, provider


def check_gemini():
    from google import genai
    from google.genai import errors

    key = os.environ.get("GEMINI_API_KEY", "")
    if not key or key == "your-key-here":
        return "No key found. Put your Gemini key in .env (GEMINI_API_KEY=...)."
    try:
        client = genai.Client()  # keep it in a variable, or Python closes it too early
        response = client.models.generate_content(
            model=model_name(), contents="Reply with the single word OK."
        )
        return f"Key works. {model_name()} replied: {(response.text or '').strip()}"
    except errors.APIError as error:
        hints = {
            400: "Bad request. If the message mentions the key, it is not valid.",
            401: "The key was rejected. Check the value in .env (no spaces or quotes).",
            403: "The key was rejected or has no access. Check it in Google AI Studio.",
            404: f"Model {model_name()} not found. Change GEMINI_MODEL in .env.",
            429: "Free-tier limit reached. Wait a minute (or until tomorrow) and try again.",
        }
        return f"Error {error.code}: {hints.get(error.code, error.message)}"


def check_claude():
    import anthropic

    try:
        response = anthropic.Anthropic().messages.create(
            model=model_name(),
            max_tokens=1000,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
        )
        reply = next((b.text for b in response.content if b.type == "text"), "").strip()
        return f"Key works. {model_name()} replied: {reply}"
    except anthropic.AuthenticationError:
        return "The key was rejected. Check ANTHROPIC_API_KEY in .env."
    except anthropic.RateLimitError:
        return "Rate limited. Your account may have no credit: check Plans & Billing."
    except anthropic.APIStatusError as error:
        return f"API error {error.status_code}: {error.message}"
    except TypeError:
        return "No key found. Put ANTHROPIC_API_KEY in .env."


def main():
    try:
        message = check_claude() if provider() == "claude" else check_gemini()
    except Exception as error:  # e.g. no internet connection
        message = f"The check failed: {type(error).__name__}: {error}"
    print(f"LLM: {provider()}\n{message}")


if __name__ == "__main__":
    main()
