"""What Claude costs on the API at list price, in USD per million tokens. Update PRICES when Anthropic's prices change.
  in / out: input and output, w5 / w1: cache writes (5-minute and 1-hour), r: cache reads"""

PRICES = {
    "claude-fable-5-2":  {"name": "Fable 5.2",  "in": 8.0,  "out": 40.0, "w5": 10.0,   "w1": 16.0, "r": 0.20},
    "claude-mythos-5-2": {"name": "Mythos 5.2", "in": 8.0,  "out": 40.0, "w5": 10.0,   "w1": 16.0, "r": 0.20},
    "claude-fable-5-1":  {"name": "Fable 5.1",  "in": 10.0, "out": 50.0, "w5": 12.5,   "w1": 20.0, "r": 0.25},
    "claude-fable-5":    {"name": "Fable 5",    "in": 10.0, "out": 50.0, "w5": 12.5,   "w1": 20.0, "r": 1.00},
    "claude-opus-5-6":   {"name": "Opus 5.6",   "in": 4.0,  "out": 20.0, "w5": 5.0,    "w1": 8.0,  "r": 0.20},
    "claude-opus-5-5":   {"name": "Opus 5.5",   "in": 4.0,  "out": 20.0, "w5": 5.0,    "w1": 8.0,  "r": 0.20},
    "claude-opus-5":     {"name": "Opus 5",     "in": 5.0,  "out": 25.0, "w5": 6.25,   "w1": 10.0, "r": 0.50},
    "claude-opus-4-8":   {"name": "Opus 4.8",   "in": 5.0,  "out": 25.0, "w5": 6.25,   "w1": 10.0, "r": 0.50},
    "claude-opus-4-7":   {"name": "Opus 4.7",   "in": 5.0,  "out": 25.0, "w5": 6.25,   "w1": 10.0, "r": 0.50},
    "claude-opus-4-6":   {"name": "Opus 4.6",   "in": 5.0,  "out": 25.0, "w5": 6.25,   "w1": 10.0, "r": 0.50},
    "claude-sonnet-5-6": {"name": "Sonnet 5.6", "in": 2.0,  "out": 10.0, "w5": 2.5,    "w1": 4.0,  "r": 0.10},
    "claude-sonnet-5-5": {"name": "Sonnet 5.5", "in": 2.0,  "out": 10.0, "w5": 2.5,    "w1": 4.0,  "r": 0.10},
    "claude-sonnet-5":   {"name": "Sonnet 5",   "in": 2.0,  "out": 10.0, "w5": 2.5,    "w1": 4.0,  "r": 0.20},
    "claude-sonnet-4-6": {"name": "Sonnet 4.6", "in": 3.0,  "out": 15.0, "w5": 3.75,   "w1": 6.0,  "r": 0.30},
    "claude-haiku-5-5":  {"name": "Haiku 5.5",  "in": 0.10, "out": 0.50, "w5": 0.125,  "w1": 0.20, "r": 0.01,
                          "long_over": 100_000, "long_x": 5.0},   # prompts over 100K tokens: $0.50 / $2.50
    "claude-haiku-4-5":  {"name": "Haiku 4.5",  "in": 1.0,  "out": 5.0,  "w5": 1.25,   "w1": 2.0,  "r": 0.10},
}
FAST_X = 2.0              # fast mode (usage.speed == "fast"): twice the standard rates
WEB_SEARCH_USD = 0.01     # $10 per 1,000 web searches
PRICES_AS_OF = "2026-11"


def price_of(model):
    """Longest matching id, so claude-opus-5 does not catch claude-opus-5-5 (and suffixes like [1m] still match)."""
    for k in sorted(PRICES, key=len, reverse=True):
        if model == k or model.startswith(k + "-") or model.startswith(k + "["):
            return k, PRICES[k]
    return None, None


def cost(model, inp, out, w5, w1, cr, web=0, fast=False):
    """USD, or None for a model without a known price."""
    _, p = price_of(model)
    if not p:
        return None
    x = FAST_X if fast else 1.0
    if p.get("long_over") and inp + cr + w5 + w1 > p["long_over"]:
        x *= p["long_x"]
    return x * (inp * p["in"] + out * p["out"] + w5 * p["w5"] + w1 * p["w1"] + cr * p["r"]) / 1e6 + web * WEB_SEARCH_USD


def rough(used):
    """About what some answers cost, from their usage: [(model, usage)]. Only for a run that was stopped before it reported its cost."""
    n, total = lambda u, k: u.get(k) if isinstance(u.get(k), int) else 0, 0.0
    for model, u in used:
        total += cost(model, n(u, "input_tokens"), n(u, "output_tokens"), n(u, "cache_creation_input_tokens"), 0, n(u, "cache_read_input_tokens")) or 0
    return total
