#!/usr/bin/env python3
"""Expose LLM vendor paygo balances and subscription quota windows as Prometheus metrics."""

import json
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("EXPORTER_PORT", "9100"))
INTERVAL = int(os.environ.get("SCRAPE_INTERVAL_SECONDS", "300"))
TIMEOUT = float(os.environ.get("SCRAPE_TIMEOUT_SECONDS", "20"))
USER_AGENT = "curl/8.5.0"

_METRIC_HELP = {
    "llm_paygo_credit_total_usd": ("gauge", "Paygo credit purchased (USD)"),
    "llm_paygo_spend_total_usd": ("gauge", "Paygo credit consumed (USD)"),
    "llm_paygo_balance_usd": ("gauge", "Paygo credit remaining (USD)"),
    "llm_paygo_balance_component_usd": ("gauge", "Paygo balance component (USD)"),
    "llm_paygo_balance_alert_threshold_usd": ("gauge", "Paygo balance alert threshold (USD)"),
    "llm_paygo_budget_limit_usd": ("gauge", "Paygo key budget limit (USD)"),
    "llm_paygo_budget_remaining_usd": ("gauge", "Paygo key budget remaining (USD)"),
    "llm_paygo_budget_spend_usd": ("gauge", "Paygo key budget spend (USD)"),
    "llm_paygo_budget_reset_timestamp_seconds": ("gauge", "Paygo key budget reset time"),
    "llm_subscription_quota_percent_used": ("gauge", "Subscription quota window consumed (percent)"),
    "llm_subscription_quota_used": ("gauge", "Subscription quota consumed (vendor native units)"),
    "llm_subscription_quota_limit": ("gauge", "Subscription quota window size (vendor native units)"),
    "llm_subscription_quota_reset_timestamp_seconds": ("gauge", "Subscription quota window reset time"),
    "llm_subscription_window_limited": ("gauge", "1 when the vendor reports the window as exhausted"),
    "llm_vendor_scrape_success": ("gauge", "Last vendor scrape succeeded"),
    "llm_vendor_scrape_duration_seconds": ("gauge", "Last vendor scrape duration"),
    "llm_vendor_last_success_timestamp_seconds": ("gauge", "Last successful vendor scrape"),
}


def reader(name):
    value = os.environ.get(name, "").strip()
    return value or None


def to_epoch(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def get_json(url, headers):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "*/*", **headers}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode())


def head(status):
    return 0.0 if str(status).lower() == "ok" else 1.0


def scrape_openrouter(emit):
    key = reader("OR_USAGE_READER")
    if not key:
        raise RuntimeError("OR_USAGE_READER unset")
    auth = {"Authorization": "Bearer " + key}
    credits = get_json("https://openrouter.ai/api/v1/credits", auth)["data"]
    total = to_float(credits.get("total_credits"))
    used = to_float(credits.get("total_usage"))
    if total is None or used is None:
        raise RuntimeError("credits payload missing totals")
    labels = {"vendor": "openrouter"}
    emit("llm_paygo_credit_total_usd", labels, total)
    emit("llm_paygo_spend_total_usd", labels, used)
    emit("llm_paygo_balance_usd", labels, total - used)
    detail = get_json("https://openrouter.ai/api/v1/key", auth)["data"]
    for budget in detail.get("budgets") or []:
        scope = budget.get("scope") or "unknown"
        budget_labels = {"vendor": "openrouter", "scope": scope}
        for field, metric in (
            ("limit_usd", "llm_paygo_budget_limit_usd"),
            ("remaining_usd", "llm_paygo_budget_remaining_usd"),
            ("spend_usd", "llm_paygo_budget_spend_usd"),
        ):
            value = to_float(budget.get(field))
            if value is not None:
                emit(metric, budget_labels, value)
        reset = to_epoch(budget.get("resets_at"))
        if reset is not None:
            emit("llm_paygo_budget_reset_timestamp_seconds", budget_labels, reset)


def scrape_opencode(emit):
    key = reader("OC_USAGE_READER")
    if not key:
        raise RuntimeError("OC_USAGE_READER unset")
    payload = get_json(
        "https://opencode.ai/zen/go/v1/usage", {"Authorization": "Bearer " + key}
    )
    windows = payload.get("usage") or {}
    if not windows:
        raise RuntimeError("usage payload empty")
    for window, state in windows.items():
        if not isinstance(state, dict):
            continue
        labels = {"vendor": "opencode", "window": window}
        percent = to_float(state.get("percent"))
        if percent is not None:
            emit("llm_subscription_quota_percent_used", labels, percent)
        reset = to_epoch(state.get("resetsAt"))
        if reset is not None:
            emit("llm_subscription_quota_reset_timestamp_seconds", labels, reset)
        emit("llm_subscription_window_limited", labels, head(state.get("status")))


def scrape_zai(emit):
    key = reader("ZAI_USAGE_READER")
    if not key:
        raise RuntimeError("ZAI_USAGE_READER unset")
    payload = get_json(
        "https://api.z.ai/api/monitor/usage/quota/limit",
        {"Authorization": key, "Accept-Language": "en-US,en"},
    )
    if payload.get("code") not in (200, "200"):
        raise RuntimeError("zai monitor code %s" % payload.get("code"))
    limits = (payload.get("data") or {}).get("limits") or []
    if not limits:
        raise RuntimeError("zai limits empty")
    for entry in limits:
        unit = entry.get("unit")
        number = entry.get("number")
        if unit == 3:
            window = "%sh" % number
        elif unit == 6:
            window = "weekly" if number == 1 else "%sw" % number
        else:
            window = "u%sn%s" % (unit, number)
        labels = {"vendor": "zai", "window": window}
        used = to_float(entry.get("currentValue"))
        limit = to_float(entry.get("usage"))
        percent = to_float(entry.get("percentage"))
        if used is not None:
            emit("llm_subscription_quota_used", labels, used)
        if limit is not None:
            emit("llm_subscription_quota_limit", labels, limit)
        if percent is not None:
            emit("llm_subscription_quota_percent_used", labels, percent)
            emit("llm_subscription_window_limited", labels, 1.0 if percent >= 100 else 0.0)
        reset_ms = to_float(entry.get("nextResetTime"))
        if reset_ms is not None:
            emit("llm_subscription_quota_reset_timestamp_seconds", labels, reset_ms / 1000.0)


def scrape_minimax_plan(emit):
    key = reader("MM_USAGE_READER")
    if not key:
        raise RuntimeError("MM_USAGE_READER unset")
    payload = get_json(
        "https://www.minimax.io/v1/token_plan/remains",
        {"Authorization": "Bearer " + key},
    )
    status = (payload.get("base_resp") or {}).get("status_code")
    if status not in (0, "0", None):
        raise RuntimeError("minimax remains status %s" % status)
    meters = payload.get("model_remains") or []
    if not meters:
        raise RuntimeError("minimax remains empty")
    for meter in meters:
        meter_name = meter.get("model_name") or "unknown"
        for window, percent_field, end_field in (
            ("5h", "current_interval_remaining_percent", "end_time"),
            ("weekly", "current_weekly_remaining_percent", "weekly_end_time"),
        ):
            remaining = to_float(meter.get(percent_field))
            if remaining is None:
                continue
            labels = {"vendor": "minimax", "window": window, "meter": meter_name}
            used = 100.0 - remaining
            emit("llm_subscription_quota_percent_used", labels, used)
            emit("llm_subscription_window_limited", labels, 1.0 if used >= 100 else 0.0)
            end_ms = to_float(meter.get(end_field))
            if end_ms is not None:
                emit("llm_subscription_quota_reset_timestamp_seconds", labels, end_ms / 1000.0)


def scrape_minimax_paygo(emit):
    key = reader("MM_PAYGO_READER")
    if not key:
        raise RuntimeError("MM_PAYGO_READER unset")
    payload = get_json(
        "https://api.minimax.io/account/query_balance",
        {"Authorization": "Bearer " + key},
    )
    status = (payload.get("base_resp") or {}).get("status_code")
    if status not in (0, "0", None):
        raise RuntimeError("minimax balance status %s" % status)
    for field, component in (
        ("available_amount", "available"),
        ("cash_balance", "cash"),
        ("voucher_balance", "voucher"),
        ("credit_balance", "credit"),
        ("owed_amount", "owed"),
    ):
        value = to_float(payload.get(field))
        if value is None:
            continue
        if component == "available":
            emit("llm_paygo_balance_usd", {"vendor": "minimax_paygo"}, value)
        emit(
            "llm_paygo_balance_component_usd",
            {"vendor": "minimax_paygo", "component": component},
            value,
        )
    threshold = to_float(payload.get("balance_alert_threshold"))
    if threshold is not None:
        emit("llm_paygo_balance_alert_threshold_usd", {"vendor": "minimax_paygo"}, threshold)


VENDORS = (
    ("openrouter", scrape_openrouter),
    ("opencode", scrape_opencode),
    ("zai", scrape_zai),
    ("minimax", scrape_minimax_plan),
    ("minimax_paygo", scrape_minimax_paygo),
)

_lock = threading.Lock()
_cache = {name: [] for name, _ in VENDORS}
_state = {
    name: {"success": 0.0, "duration": 0.0, "last_success": 0.0} for name, _ in VENDORS
}
_refreshed = 0.0


def refresh():
    global _refreshed
    for name, scraper in VENDORS:
        started = time.time()
        lines = []
        try:
            scraper(lambda metric, labels, value: lines.append((metric, labels, value)))
        except Exception as exc:  # noqa: BLE001 - per-vendor failure must not break the endpoint
            print("scrape %s failed: %s" % (name, exc), file=sys.stderr, flush=True)
            _state[name]["success"] = 0.0
        else:
            _cache[name] = lines
            _state[name]["success"] = 1.0
            _state[name]["last_success"] = time.time()
        _state[name]["duration"] = time.time() - started
    _refreshed = time.time()


def render():
    body = []
    for name, _ in VENDORS:
        state = _state[name]
        body.extend(_cache[name])
        body.append(("llm_vendor_scrape_success", {"vendor": name}, state["success"]))
        body.append(
            ("llm_vendor_scrape_duration_seconds", {"vendor": name}, state["duration"])
        )
        body.append(
            (
                "llm_vendor_last_success_timestamp_seconds",
                {"vendor": name},
                state["last_success"],
            )
        )

    lines = []
    grouped = {}
    for metric, labels, value in body:
        grouped.setdefault(metric, []).append((labels, value))
    for metric, samples in grouped.items():
        family = _METRIC_HELP.get(metric, ("gauge", metric))
        lines.append("# HELP %s %s" % (metric, family[1]))
        lines.append("# TYPE %s %s" % (metric, family[0]))
        for labels, value in samples:
            if labels:
                rendered = ",".join(
                    '%s="%s"' % (k, v) for k, v in sorted(labels.items())
                )
                lines.append("%s{%s} %s" % (metric, rendered, value))
            else:
                lines.append("%s %s" % (metric, value))
    return "\n".join(lines) + "\n"


def metrics_text():
    with _lock:
        if time.time() - _refreshed >= INTERVAL:
            refresh()
        return render()


def refresher():
    while True:
        time.sleep(INTERVAL)
        try:
            with _lock:
                refresh()
        except Exception as exc:  # noqa: BLE001
            print("refresh loop error: %s" % exc, file=sys.stderr, flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/metrics"):
            payload = metrics_text().encode()
            code, content_type = 200, "text/plain; version=0.0.4; charset=utf-8"
        elif self.path.startswith("/healthz"):
            payload, code, content_type = b"ok\n", 200, "text/plain"
        else:
            payload, code, content_type = b"not found\n", 404, "text/plain"
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):  # noqa: D401
        return


if __name__ == "__main__":
    threading.Thread(target=refresher, daemon=True).start()
    print("usage-exporter listening on %d" % PORT, flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
