#!/usr/bin/env python3
"""Zero-dependency starter for Pluck's ecommerce agent surface.

Three read-only paths, no wallet and no spend:

1. Free preview API   GET https://plucklive.com/api/v1/<endpoint>
2. Official MCP server POST https://plucklive.com/api/mcp (JSON-RPC over HTTP)
3. x402 v2 challenge   GET https://plucklive.com/api/x402/<endpoint> (inspect only)

The script never signs a payment, never sends a PAYMENT-SIGNATURE header and
never asks for a private key. An optional free trial key is read from the
PLUCK_API_KEY environment variable; it is never accepted as a command-line
argument, because arguments are visible in process listings.
"""

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.0.0"
DEFAULT_BASE = "https://plucklive.com"
USER_AGENT = (
    "pluck-commerce-starter/1.0 "
    "(+https://github.com/fabiofurlano/pluck-commerce-starter)"
)

# command name -> (free preview endpoint, required parameters)
FREE_ENDPOINTS = {
    "hook": ("score-hook", ("hook",)),
    "markdown": ("url-markdown", ("url",)),
    "shopify": ("shopify-extract", ("url",)),
    "seo": ("seo-meta-audit", ("url",)),
    "domain": ("domain-intel", ("domain",)),
    "email": ("email-verify", ("email",)),
    "tech": ("store-tech-stack", ("url",)),
    "github": ("github-repo", ("repo",)),
    "reddit": ("reddit-thread", ("url",)),
    "compliance": ("tiktok-compliance", ("script",)),
}

X402_ENDPOINTS = {
    "url-markdown": ("url",),
    "email-verify": ("email",),
    "domain-intel": ("domain",),
    "github-repo": ("repo",),
    "reddit-thread": ("url",),
    "store-tech-stack": ("url",),
    "seo-meta-audit": ("url",),
    "shopify-extract": ("url",),
    "tiktok-compliance": ("script",),
    "score-hook": ("hook",),
    "tiktok-script": ("product",),
    "objection-replies": ("product", "objection"),
    "competitor-audit": ("url",),
    "product-pack": ("url",),
    "full-store-audit": ("url",),
    "tiktok-campaign-pack": ("url",),
    "company-enrich": ("domain",),
    "store-compliance": ("url",),
}


class ApiError(Exception):
    """An HTTP or transport failure with the response details kept intact."""

    def __init__(self, status, message, payload=None, headers=None):
        super().__init__(message)
        self.status = status
        self.payload = payload or {}
        self.headers = headers or {}


def base_url(value=None):
    return (value or os.environ.get("PLUCK_BASE_URL") or DEFAULT_BASE).rstrip("/")


def build_url(base, path, params):
    query = urllib.parse.urlencode(
        {key: value for key, value in params.items() if value is not None}
    )
    return base + path + (("?" + query) if query else "")


def parse_sse(text):
    """Return the first JSON object carried by an SSE response."""
    chunks = []
    for line in text.splitlines():
        if line.startswith("data:"):
            chunks.append(line[5:].strip())
    if not chunks:
        raise ValueError("no data: line in event-stream response")
    return json.loads("\n".join(chunks))


def decode_payment_required(header):
    """Decode the base64 PAYMENT-REQUIRED header into its x402 JSON."""
    padded = header + ("=" * (-len(header) % 4))
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def http_json(url, data=None, headers=None, method=None):
    """Perform one request and return (status, headers, payload, elapsed_ms)."""
    body = None
    request_headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if headers:
        request_headers.update(headers)
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        request_headers["Content-Type"] = "application/json"

    api_key = os.environ.get("PLUCK_API_KEY")
    if api_key:
        request_headers["x-pluck-key"] = api_key

    request = urllib.request.Request(
        url, data=body, headers=request_headers, method=method
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            elapsed = round((time.time() - started) * 1000)
            content_type = response.headers.get("Content-Type", "")
            text = raw.decode("utf-8", "replace")
            if "text/event-stream" in content_type:
                payload = parse_sse(text)
            else:
                payload = json.loads(text) if text.strip() else {}
            return response.status, dict(response.headers), payload, elapsed
    except urllib.error.HTTPError as error:
        raw = error.read()
        text = raw.decode("utf-8", "replace")
        try:
            payload = json.loads(text) if text.strip() else {}
        except ValueError:
            payload = {"error": text[:500]}
        message = payload.get("error") or error.reason or "HTTP error"
        raise ApiError(error.code, message, payload, dict(error.headers))
    except urllib.error.URLError as error:
        raise ApiError(0, "network error: %s" % error.reason)


def request_free(command, args, base):
    endpoint, required = FREE_ENDPOINTS[command]
    params = {}
    for name in required:
        value = getattr(args, name.replace("-", "_"))
        if value is None:
            raise SystemExit("missing --%s" % name)
        params[name] = value
    if command == "hook" and getattr(args, "product", None):
        params["product"] = args.product
    url = build_url(base, "/api/v1/" + endpoint, params)
    return url, http_json(url)


def short_product_name(title, limit=64):
    """Trim a storefront title to a usable hook subject."""
    name = (title or "this product").split("|")[0].strip()
    name = name.split(" — ")[0].strip()
    if len(name) > limit:
        name = name[: limit - 1].rstrip() + "…"
    return name


def rank_hooks(scores):
    """Order hook results by score, highest first; ties keep input order."""
    return sorted(scores, key=lambda item: item.get("score", 0), reverse=True)


def format_brief(product, hooks, seo, captured_at):
    title = product.get("title") or "Untitled product"
    ranked = rank_hooks(hooks)
    lines = [
        "# Merchant brief: %s" % title,
        "",
        "Captured live from Pluck on %s." % captured_at,
        "",
        "## Product",
        "",
        "- **Title:** %s" % title,
        "- **Brand:** %s" % (product.get("brand") or "not reported"),
        "- **Price:** %s %s"
        % (product.get("priceUsd", "not reported"), product.get("currency") or ""),
        "- **Variants:** %s"
        % len(product.get("variants") or []),
        "",
    ]
    facts = product.get("facts") or []
    if facts:
        lines.append("**Extracted facts**")
        lines.append("")
        for fact in facts:
            lines.append("- %s" % fact)
        lines.append("")

    lines.extend(
        [
            "## Hook scores (0–3, gemini-decision-1)",
            "",
            "| Hook | Score | Verdict | Latency |",
            "|---|---:|---|---:|",
        ]
    )
    for item in ranked:
        lines.append(
            "| %s | %s | %s | %s ms |"
            % (
                item.get("hook", "").replace("|", "\\|"),
                item.get("score", "n/a"),
                item.get("verdict", "n/a"),
                item.get("latencyMs", "n/a"),
            )
        )
    lines.append("")
    if ranked:
        winner = ranked[0]
        lines.append(
            "**Best opening hook:** “%s” scored **%s/3 (%s)**."
            % (winner.get("hook", ""), winner.get("score"), winner.get("verdict"))
        )
        lines.append("")

    lines.extend(
        [
            "## Storefront SEO / GEO audit",
            "",
            "```json",
            json.dumps(seo, indent=2, ensure_ascii=False),
            "```",
            "",
            "---",
            "",
            "Generated by `pluck_starter.py workflow`. Read-only: no wallet, no payment, no writes.",
        ]
    )
    return "\n".join(lines) + "\n"


def mcp_text(result):
    """Return the text blocks of an MCP tools/call result."""
    content = (result.get("result") or {}).get("content") or []
    return [
        item.get("text")
        for item in content
        if item.get("type") == "text" and item.get("text")
    ]


def print_json(payload, compact=False):
    if compact:
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))


def report_api_error(error):
    if error.status == 429:
        mint = error.payload.get("mintFreeKeyUrl", "https://plucklive.com/api/keys/free")
        print("QUOTA: %s" % error, file=sys.stderr)
        print("Free preview limit reached. A free 30-day key (100 calls/day, no card or wallet) is at %s." % mint, file=sys.stderr)
        return 2
    if error.status == 402:
        print("PAYMENT REQUIRED: %s" % error, file=sys.stderr)
        print("This starter never pays. Inspect the challenge with: pluck_starter.py x402 <endpoint> ...", file=sys.stderr)
        return 3
    print("ERROR%s: %s" % ((" %s" % error.status) if error.status else "", error), file=sys.stderr)
    return 1


def cmd_free(args):
    try:
        url, (status, headers, payload, elapsed) = request_free(
            args.command, args, base_url(args.base)
        )
    except ApiError as error:
        return report_api_error(error)
    if args.verbose:
        print("GET %s -> HTTP %s in %s ms" % (url, status, elapsed), file=sys.stderr)
    print_json(payload)
    return 0


def cmd_mcp(args):
    base = base_url(args.base)
    url = base + "/api/mcp"
    session = {}

    def call(payload):
        headers = {
            "Accept": "application/json, text/event-stream",
        }
        if session.get("id"):
            headers["MCP-Session-Id"] = session["id"]
        status, response_headers, body, elapsed = http_json(
            url, data=payload, headers=headers, method="POST"
        )
        for key, value in response_headers.items():
            if key.lower() == "mcp-session-id":
                session["id"] = value
        return body, elapsed

    try:
        init, init_ms = call(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "pluck-commerce-starter",
                        "version": VERSION,
                    },
                },
            }
        )
        # The initialized notification has no response; some servers accept it
        # statelessly, so a failure here must not hide a working tools/list.
        try:
            call({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except ApiError:
            pass
        listing, list_ms = call(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        )
    except ApiError as error:
        return report_api_error(error)

    server = (init.get("result") or {}).get("serverInfo") or {}
    tools = ((listing.get("result") or {}).get("tools")) or []
    summary = {
        "server": server.get("name"),
        "version": server.get("version"),
        "protocolVersion": (init.get("result") or {}).get("protocolVersion"),
        "tool_count": len(tools),
        "initialize_ms": init_ms,
        "tools_list_ms": list_ms,
        "tools": [tool.get("name") for tool in tools],
    }
    if args.json:
        print_json(summary)
    else:
        print("MCP server: %s %s" % (summary["server"], summary["version"]))
        print("Protocol:   %s" % summary["protocolVersion"])
        print("Tools:      %d (initialize %s ms, tools/list %s ms)" % (
            summary["tool_count"], summary["initialize_ms"], summary["tools_list_ms"]
        ))
        if args.tools:
            for name in summary["tools"]:
                print("  - %s" % name)
    return 0


def cmd_mcp_call(args):
    base = base_url(args.base)
    url = base + "/api/mcp"
    session = {}
    arguments = {}
    for pair in args.arg or []:
        if "=" not in pair:
            print("--arg must be name=value", file=sys.stderr)
            return 1
        name, value = pair.split("=", 1)
        arguments[name] = value

    def call(payload):
        headers = {"Accept": "application/json, text/event-stream"}
        if session.get("id"):
            headers["MCP-Session-Id"] = session["id"]
        status, response_headers, body, elapsed = http_json(
            url, data=payload, headers=headers, method="POST"
        )
        for key, value in response_headers.items():
            if key.lower() == "mcp-session-id":
                session["id"] = value
        return body, elapsed

    try:
        call(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "pluck-commerce-starter",
                        "version": VERSION,
                    },
                },
            }
        )
        try:
            call({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except ApiError:
            pass
        result, elapsed = call(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": args.tool, "arguments": arguments},
            }
        )
    except ApiError as error:
        return report_api_error(error)

    if result.get("error"):
        print_json(result["error"])
        return 1
    texts = mcp_text(result)
    if not texts:
        print_json(result)
        return 0
    for text in texts:
        try:
            print_json(json.loads(text), compact=not args.pretty)
        except ValueError:
            print(text)
    if args.verbose:
        print("tools/call -> %s ms" % elapsed, file=sys.stderr)
    return 0


def cmd_x402(args):
    endpoint = args.endpoint
    required = X402_ENDPOINTS.get(endpoint, ())
    params = {}
    for pair in args.param or []:
        if "=" not in pair:
            print("--param must be name=value", file=sys.stderr)
            return 1
        name, value = pair.split("=", 1)
        params[name] = value
    missing = [name for name in required if name not in params]
    if missing:
        print("missing --param %s" % ", ".join(missing), file=sys.stderr)
        return 1

    url = build_url(base_url(args.base), "/api/x402/" + endpoint, params)
    try:
        status, headers, payload, elapsed = http_json(url)
    except ApiError as error:
        if error.status != 402:
            return report_api_error(error)
        header = None
        for key, value in error.headers.items():
            if key.lower() == "payment-required":
                header = value
                break
        if not header:
            print("HTTP 402 without a PAYMENT-REQUIRED header", file=sys.stderr)
            return 1
        try:
            challenge = decode_payment_required(header)
        except (ValueError, KeyError) as decode_error:
            print("Could not decode PAYMENT-REQUIRED: %s" % decode_error, file=sys.stderr)
            return 1
        summary = {
            "endpoint": endpoint,
            "url": url,
            "http_status": 402,
            "x402Version": challenge.get("x402Version"),
            "error": challenge.get("error"),
            "resource": (challenge.get("resource") or {}).get("url"),
            "accepts": [
                {
                    "scheme": item.get("scheme"),
                    "network": item.get("network"),
                    "amount": item.get("amount"),
                    "asset": item.get("asset"),
                    "payTo": item.get("payTo"),
                }
                for item in challenge.get("accepts") or []
            ],
            "payment_sent": False,
            "note": "Challenge inspected only. No wallet, signature or payment was used.",
        }
        print_json(summary)
        return 0
    print_json(
        {
            "endpoint": endpoint,
            "url": url,
            "http_status": status,
            "unexpected": "endpoint answered without payment",
            "payload": payload,
            "elapsed_ms": elapsed,
            "payment_sent": False,
        }
    )
    return 0


def cmd_workflow(args):
    base = base_url(args.base)
    product = None
    hooks = []
    seo = None

    def free(endpoint, params):
        url = build_url(base, "/api/v1/" + endpoint, params)
        status, headers, payload, elapsed = http_json(url)
        return payload, elapsed

    try:
        product, _ = free("shopify-extract", {"url": args.product_url})
    except ApiError as error:
        return report_api_error(error)

    name = short_product_name(product.get("title"))
    candidates = args.hook or [
        "Stop scrolling if your %s keeps letting you down." % name,
        "I tested %s for 30 days — here is what actually changed." % name,
        "3 things nobody tells you before buying %s." % name,
    ]
    if len(candidates) != 3:
        print("pass exactly three --hook values, or none for the defaults", file=sys.stderr)
        return 1

    try:
        for hook in candidates:
            result, elapsed = free("score-hook", {"hook": hook, "product": name})
            result = dict(result)
            result["hook"] = hook
            result.setdefault("latencyMs", elapsed)
            hooks.append(result)
        seo, _ = free("seo-meta-audit", {"url": args.product_url})
    except ApiError as error:
        return report_api_error(error)

    captured_at = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    brief = format_brief(product, hooks, seo, captured_at)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(brief)
        print("wrote %s" % args.out, file=sys.stderr)
    else:
        print(brief, end="")
    return 0


def cmd_verify(args):
    base = base_url(args.base)
    rows = []

    # MCP is free and does not consume the preview quota.
    try:
        status, headers, init, init_ms = http_json(
            base + "/api/mcp",
            data={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "verify", "version": VERSION},
                },
            },
            headers={"Accept": "application/json, text/event-stream"},
            method="POST",
        )
        server = (init.get("result") or {}).get("serverInfo") or {}
        rows.append(("mcp", "PASS", "%s %s, HTTP %s, %s ms" % (
            server.get("name"), server.get("version"), status, init_ms
        )))
    except ApiError as error:
        rows.append(("mcp", "FAIL", str(error)))

    # One free endpoint: PASS, QUOTA (shared 5/day cap), or FAIL.
    try:
        url = build_url(base, "/api/v1/domain-intel", {"domain": "plucklive.com"})
        status, headers, payload, elapsed = http_json(url)
        rows.append(("free preview", "PASS", "HTTP %s, %s ms, score=%s" % (
            status, elapsed, payload.get("securityScore")
        )))
    except ApiError as error:
        if error.status == 429:
            rows.append(("free preview", "QUOTA", "5 calls/day cap reached; not a failure"))
        else:
            rows.append(("free preview", "FAIL", str(error)))

    # A 402 challenge proves the paid rail is reachable without paying.
    try:
        url = build_url(base, "/api/x402/shopify-extract", {"url": "https://plucklive.com/"})
        status, headers, payload, elapsed = http_json(url)
        rows.append(("x402 rail", "PASS", "HTTP %s without payment" % status))
    except ApiError as error:
        if error.status == 402:
            rows.append(("x402 rail", "PASS", "HTTP 402 challenge received; no payment sent"))
        else:
            rows.append(("x402 rail", "FAIL", str(error)))

    width = max(len(name) for name, _, _ in rows)
    for name, state, detail in rows:
        print("%-*s  %-5s  %s" % (width, name, state, detail))

    failed = any(state == "FAIL" for _, state, _ in rows)
    return 1 if failed else 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="pluck_starter.py",
        description="Read-only Pluck starter: free previews, MCP and x402 inspection.",
        epilog="Docs: https://plucklive.com/agents  |  No wallet or payment is ever used.",
    )
    parser.add_argument("--base", help="override https://plucklive.com (default: $PLUCK_BASE_URL)")
    parser.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name, (endpoint, required) in FREE_ENDPOINTS.items():
        sub = subparsers.add_parser(name, help="free preview: %s" % endpoint)
        if name == "hook":
            sub.add_argument("hook", help="3-second opening hook (5–220 chars)")
            sub.add_argument("--product", help="optional product name")
        elif name == "domain":
            sub.add_argument("domain", help="domain, e.g. shopify.com")
        elif name == "email":
            sub.add_argument("email", help="email address to verify")
        elif name == "github":
            sub.add_argument("repo", help="owner/name or GitHub URL")
        elif name == "compliance":
            sub.add_argument("script", help="TikTok Shop or UGC script")
        else:
            sub.add_argument("url", help="public HTTPS URL")
        sub.add_argument("--verbose", action="store_true", help="print request timing to stderr")
        sub.set_defaults(func=cmd_free, command=name)

    mcp = subparsers.add_parser("mcp", help="MCP initialize + tools/list")
    mcp.add_argument("--tools", action="store_true", help="print every tool name")
    mcp.add_argument("--json", action="store_true", help="machine-readable summary")
    mcp.set_defaults(func=cmd_mcp)

    mcp_call = subparsers.add_parser(
        "mcp-call", help="call one official MCP tool (free tools need no payment)"
    )
    mcp_call.add_argument("tool", help="tool name from: pluck_starter.py mcp --tools")
    mcp_call.add_argument("--arg", action="append", metavar="NAME=VALUE")
    mcp_call.add_argument("--pretty", action="store_true", help="indent the JSON output")
    mcp_call.add_argument("--verbose", action="store_true", help="print timing to stderr")
    mcp_call.set_defaults(func=cmd_mcp_call)

    x402 = subparsers.add_parser("x402", help="inspect an x402 402 challenge without paying")
    x402.add_argument("endpoint", choices=sorted(X402_ENDPOINTS))
    x402.add_argument("--param", action="append", metavar="NAME=VALUE")
    x402.set_defaults(func=cmd_x402)

    workflow = subparsers.add_parser(
        "workflow", help="5-call merchant workflow: product + 3 hooks + SEO audit"
    )
    workflow.add_argument("product_url", help="public Shopify or product URL")
    workflow.add_argument("--hook", action="append", help="override a hook (use three times)")
    workflow.add_argument("--out", help="write the Markdown brief to a file")
    workflow.set_defaults(func=cmd_workflow)

    verify = subparsers.add_parser("verify", help="live health check; quota is not a failure")
    verify.set_defaults(func=cmd_verify)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
