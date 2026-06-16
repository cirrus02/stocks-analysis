from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from typing import List, Optional

from openai import OpenAI

from .source import NewsItem

# ---------------------------------------------------------------------------
# Result model
# ---------------------------------------------------------------------------

def _parse_published(published: str) -> Optional[datetime]:
    """Parse an RFC-2822 or ISO-8601 date string into an aware datetime, or None."""
    if not published:
        return None
    try:
        return parsedate_to_datetime(published)  # handles RFC-2822 (RSS standard)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(published, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _recency_weight(published: str, half_life_days: float = 7.0) -> float:
    """
    Exponential decay weight based on article age.

    Returns 1.0 for a brand-new article, approaching 0 as the article ages.
    ``half_life_days`` sets how many days before the weight halves (default 7).
    Returns 1.0 when the date cannot be parsed.
    """
    dt = _parse_published(published)
    if dt is None:
        return 1.0
    age_days = (datetime.now(timezone.utc) - dt).total_seconds() / 86400
    age_days = max(age_days, 0.0)
    return 2 ** (-age_days / half_life_days)


@dataclass
class SentimentResult:
    """Reader sentiment inferred from a news item."""

    title: str
    url: str
    symbol: str
    published: str

    # One of: "very_bullish" | "bullish" | "neutral" | "bearish" | "very_bearish"
    sentiment: str

    # Confidence score 0.0–1.0
    confidence: float

    # Exponential-decay weight by article age (1.0 = today, ~0.5 after half_life_days)
    recency_weight: float

    # Short rationale from the LLM
    reasoning: str

    # Raw token usage for cost tracking (may be None if not requested)
    usage: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Prompt helpers
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a financial sentiment analyst. Given a news headline and its summary, \
determine the likely emotional reaction of a retail investor reading this news. \
Focus on how the *reader* would feel about the stock or market mentioned, not \
your own opinion.

Respond with a single valid JSON object using exactly these keys:
{
  "sentiment": "<very_bullish|bullish|neutral|bearish|very_bearish>",
  "confidence": <float between 0.0 and 1.0>,
  "reasoning": "<one or two sentence explanation>"
}
Do not include any text outside the JSON object."""


def _build_user_message(title: str, summary: str, symbol: str) -> str:
    parts = [f"Symbol: {symbol}", f"Headline: {title}"]
    if summary and summary.strip():
        parts.append(f"Summary: {summary.strip()}")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Core function
# ---------------------------------------------------------------------------

def analyze_sentiment(
    item: NewsItem,
    *,
    client: Optional[OpenAI] = None,
    model: str = "gpt-4o-mini",
    temperature: float = 0.2,
) -> SentimentResult:
    """
    Feed a NewsItem's title and summary to an OpenAI model and return the
    inferred reader sentiment.

    Parameters
    ----------
    item:
        The news item to analyse.
    client:
        An ``openai.OpenAI`` instance. If *None*, a default client is created
        from the ``OPENAI_API_KEY`` environment variable.
    model:
        OpenAI model name (default ``gpt-4o-mini`` for cost efficiency).
    temperature:
        Sampling temperature; lower = more deterministic.

    Returns
    -------
    SentimentResult
        Dataclass with sentiment label, confidence, and LLM reasoning.

    Raises
    ------
    ValueError
        If the LLM returns a response that cannot be parsed as valid JSON.
    openai.OpenAIError
        On API errors (auth, rate-limit, etc.).
    """
    if client is None:
        client = OpenAI()

    user_msg = _build_user_message(
        title=item.title,
        summary=item.summary,
        symbol=item.symbol,
    )

    response = client.chat.completions.create(
        model=model,
        temperature=temperature,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
    )

    raw = response.choices[0].message.content or ""

    # Strip markdown code fences that some models add around the JSON block.
    # Handles: ```json\n{...}\n``` and ```\n{...}\n```
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned.strip())

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"LLM returned non-JSON response: {raw!r}"
        ) from exc

    valid_sentiments = {"very_bullish", "bullish", "neutral", "bearish", "very_bearish"}
    sentiment = str(parsed.get("sentiment", "neutral")).lower()
    if sentiment not in valid_sentiments:
        sentiment = "neutral"

    try:
        confidence = float(parsed.get("confidence", 0.5))
        confidence = max(0.0, min(1.0, confidence))
    except (TypeError, ValueError):
        confidence = 0.5

    reasoning = str(parsed.get("reasoning", "")).strip()

    usage = {}
    if response.usage:
        usage = {
            "prompt_tokens": response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
            "total_tokens": response.usage.total_tokens,
        }

    return SentimentResult(
        title=item.title,
        url=item.url,
        symbol=item.symbol,
        published=item.published,
        sentiment=sentiment,
        confidence=confidence,
        recency_weight=_recency_weight(item.published),
        reasoning=reasoning,
        usage=usage,
    )


# ---------------------------------------------------------------------------
# Batch helper
# ---------------------------------------------------------------------------

def analyze_sentiment_batch(
    items: List[NewsItem],
    *,
    client: Optional[OpenAI] = None,
    model: str = "gpt-4o-mini",
    temperature: float = 0.2,
    skip_errors: bool = True,
) -> List[SentimentResult]:
    """
    Analyse sentiment for a list of NewsItems sequentially.

    Parameters
    ----------
    items:
        News items to analyse.
    client:
        Shared ``openai.OpenAI`` instance (created once if not provided).
    model:
        OpenAI model name.
    temperature:
        Sampling temperature.
    skip_errors:
        If *True*, items that raise an exception are silently skipped.
        If *False*, the first error propagates immediately.

    Returns
    -------
    List[SentimentResult]
        One result per successfully analysed item.
    """
    if client is None:
        client = OpenAI()

    results: List[SentimentResult] = []
    for item in items:
        try:
            results.append(
                analyze_sentiment(
                    item,
                    client=client,
                    model=model,
                    temperature=temperature,
                )
            )
        except Exception:
            if not skip_errors:
                raise
    return results
