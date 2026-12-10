# Pluck Commerce Starter

A zero-dependency Python starter for [Pluck](https://plucklive.com)'s ecommerce
agent surface: **free preview APIs**, the **official MCP server**, and
**read-only x402 v2 challenge inspection**.

No wallet. No API key required for the free path. No payment is ever signed or
sent. The whole client is one file and the Python standard library.

Nothing here requires a purchase, subscription or API key. The x402 rail is
optional and the starter only inspects its challenge.

Built as an open-source example for a Pluck Taskmarket bounty. The repository
was produced by an AI agent operating under human authorization, and every
result shown below is from a real request, labelled with the date it was made.

---

## Why this repo

Most agent starters wrap one endpoint and stop there. This one shows the three
ways Pluck is actually meant to be used by an agent:

| Path | Endpoint | Auth | Cost |
|---|---|---|---|
| Free preview | `GET /api/v1/<tool>` | none (5 calls/day per IP) | $0 |
| Official MCP | `POST /api/mcp` | none | $0 |
| Paid x402 | `GET /api/x402/<tool>` | x402 / MPP / `x-pluck-key` | $0.002–$0.25 |

The starter deliberately **does not implement payments**. Instead it decodes a
live `402 Payment Required` challenge so a developer can see the network,
asset, amount and recipient before deciding whether to integrate a wallet.

Useful links:

- [Pluck home](https://plucklive.com)
- [Agents and APIs](https://plucklive.com/agents)
- [Free TikTok hook scorer](https://plucklive.com/tools/tiktok-hook-scorer)
- [Pricing](https://plucklive.com/pricing)
- [MCP server](https://plucklive.com/api/mcp)

## Quick start

```bash
git clone https://github.com/fabiofurlano/pluck-commerce-starter.git
cd pluck-commerce-starter
python3 --version        # 3.9+
python3 pluck_starter.py verify
```

`verify` checks the MCP handshake, one free preview and the x402 rail. A shared
free-preview quota of 5 calls/day is reported as `QUOTA`, not as a failure, so
the check stays useful after the daily cap:

```text
mcp           PASS   pluck-mcp 1.5.0, HTTP 200, 244 ms
free preview  QUOTA  5 calls/day cap reached; not a failure
x402 rail     PASS   HTTP 402 challenge received; no payment sent
```

## MCP in one line

```bash
claude mcp add --transport http pluck https://plucklive.com/api/mcp
```

Ready-made configs are in [`mcp/`](mcp/):

- `claude_desktop_config.json`
- `cursor_mcp.json`

Check the server without an MCP client:

```bash
python3 pluck_starter.py mcp --tools
```

Live result on 2026-12-10:

```text
MCP server: pluck-mcp 1.5.0
Protocol:   2025-03-26
Tools:      23 (initialize 226 ms, tools/list 248 ms)
```

The bounty text mentions 16 tools. The live server returned **23**. The starter
prints whatever the server reports instead of hard-coding a count.

## Commands

| Command | What it calls |
|---|---|
| `hook "<hook>" --product "<name>"` | free TikTok 3-second hook score |
| `markdown <url>` | URL to clean Markdown / JSON-LD |
| `shopify <url>` | structured Shopify product extract |
| `seo <url>` | SEO + AI/GEO audit |
| `domain <domain>` | DNS, SPF/DMARC, HTTPS intel |
| `email <address>` | syntax, MX and deliverability check |
| `tech <url>` | storefront tech-stack detector |
| `github <owner/repo>` | public repository metadata |
| `reddit <url>` | thread + top comments extractor |
| `compliance "<script>"` | TikTok Shop policy screener |
| `mcp [--tools] [--json]` | MCP initialize + `tools/list` |
| `mcp-call <tool> --arg k=v` | call one official MCP tool; compact JSON |
| `x402 <endpoint> --param k=v` | decode a live 402 without paying |
| `workflow <product-url>` | 5-call merchant workflow (below) |
| `verify` | live health check |

Every free command prints the endpoint JSON as-is, so it pipes into `jq` or
another program. `--verbose` prints the request URL, status and latency to
stderr.

### Optional free trial key

The free mirror allows 5 calls/day per IP. A 30-day key with 100 calls/day and
no card or wallet is available at
[plucklive.com/api/keys/free](https://plucklive.com/api/keys/free). If you have
one, export it; it is never accepted as a command-line argument:

```bash
export PLUCK_API_KEY="plk1..."
```

## The 5-call merchant workflow

```bash
python3 pluck_starter.py workflow https://plucklive.com/for/matcha
```

It performs exactly five free calls:

1. extract the product (title, price, variants, facts),
2. score three opening hooks,
3. audit the storefront's SEO/GEO.

It then prints a Markdown merchant brief with a ranked hook table and the best
opening hook. `--out brief.md` writes the file instead of stdout; `--hook` can
replace each default hook.

The five-call flow is covered end-to-end by a local mock-server test, so the
plumbing is verified without spending the daily quota.

## Live evidence (2026-12-10, 19:54–20:05 UTC)

Full transcript: [`evidence/2026-12-10-live.txt`](evidence/2026-12-10-live.txt),
machine-readable copy: [`examples/live-output.json`](examples/live-output.json).

**Three hook scores produced by the script through the official MCP server**
(no payment, API key or preview quota). This is the exact reproducible command:

```bash
for h in 'Stop scrolling if your matcha is bitter' \
         'This $38 Uji matcha tin made me quit $7 cafe lattes' \
         'Check out our new matcha tin, link in bio'; do
  python3 pluck_starter.py mcp-call score_tiktok_hook \
    --arg "hook=$h" --arg "product=Uji matcha"
 done
```

```json
{"score":1.68,"verdict":"strong","probabilities":{"0":0.08639621843160951,"1":0.3098603146911867,"2":0.4366198387788728,"3":0.16712362809833106},"engine":"gemini-decision-1","latencyMs":179,"x402Endpoint":"https://plucklive.com/api/x402/score-hook","proPassUrl":"https://plucklive.com/api/billing/instant?plan=pass"}
{"score":2.33,"verdict":"viral","probabilities":{"0":0.013966587685410913,"1":0.09961543113865225,"2":0.43302680213639805,"3":0.45339117903953885},"engine":"gemini-decision-1","latencyMs":226,"x402Endpoint":"https://plucklive.com/api/x402/score-hook","proPassUrl":"https://plucklive.com/api/billing/instant?plan=pass"}
{"score":0.16,"verdict":"weak","probabilities":{"0":0.8500493139640724,"1":0.13717752648393333,"2":0.010667021826794241,"3":0.002106137725199961},"engine":"gemini-decision-1","latencyMs":192,"x402Endpoint":"https://plucklive.com/api/x402/score-hook","proPassUrl":"https://plucklive.com/api/billing/instant?plan=pass"}
```

**HTTP hook score** (`/api/v1/score-hook`, 199 ms, before the preview cap):

```json
{
  "score": 1.53,
  "verdict": "strong",
  "probabilities": {
    "0": 0.1313950008332945,
    "1": 0.3504815767464284,
    "2": 0.3783528456683726,
    "3": 0.1397705767519046
  },
  "engine": "gemini-decision-1",
  "latencyMs": 199
}
```

**Shopify extract** (`/api/v1/shopify-extract`, 269 ms):

```json
{
  "sourceUrl": "https://plucklive.com/for/skincare",
  "title": "Pluck for Skincare & Serums | Interactive AI TikTok Shop Host",
  "brand": "Plucklive",
  "priceUsd": 0,
  "currency": "USD",
  "variants": [{"id": "v-default", "label": "Standard", "priceCents": 0, "inStock": true}],
  "facts": [
    "24/7 AI video hosts that answer skincare ingredient questions live.",
    "Paste any Shopify or TikTok Shop URL to launch a grounded AI voice host and export 9:16 TikTok MP4 videos."
  ]
}
```

**Domain intel** (`/api/v1/domain-intel`, 55 ms): `httpsReachable: true`,
`httpStatus: 200`, `serverHeader: "Vercel"`, `securityScore: 50`, no SPF or
DMARC record published.

**URL to Markdown** (`/api/v1/url-markdown`, 111 ms): title
`"Pluck | TikTok Shop Compliance Guard & 23 Ecommerce Agent APIs"`, 10 words,
JSON-LD types `["SoftwareApplication", "Offer"]`.

After those HTTP captures the shared IP hit the 5-call cap, so the remaining
six preview commands were not separately captured. They use the same documented
`/api/v1/` mirror pattern. The MCP tool path remained available after the cap:
the three scores above were produced by the script at 20:05 UTC with no payment
and no API key.

## x402 inspection without a wallet

```bash
python3 pluck_starter.py x402 shopify-extract \
  --param url=https://plucklive.com/for/skincare
```

Live output, abbreviated:

```json
{
  "http_status": 402,
  "x402Version": 2,
  "accepts": [
    {
      "scheme": "exact",
      "network": "eip155:8453",
      "amount": "5000",
      "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
      "payTo": "0xF6e3166Bf52751813215A0e2BF2f96B6f7DdC228"
    }
  ],
  "payment_sent": false
}
```

`amount` is in the asset's base units: `5000` = 0.005 USDC on Base. The command
never sends `PAYMENT-SIGNATURE` and never reads a private key.

## Design choices

- **Standard library only.** One file, no supply chain, no install step. It runs
  on a clean Python 3.9+ machine.
- **Read-only by construction.** There is no signing code, no wallet import, no
  `PAYMENT-SIGNATURE` header and no write endpoint. `x402` only decodes the
  server's challenge.
- **Quota-aware.** 429 is a distinct state with the mint URL printed, not a
  generic crash. `verify` treats it as `QUOTA` and still exits 0.
- **MCP without an SDK.** A raw JSON-RPC `initialize` + `tools/list` handshake,
  with session-header handling and SSE fallback, proves the server works
  without adding a dependency.
- **No secrets in argv.** The optional key comes from `PLUCK_API_KEY`, because
  command-line arguments are visible in process listings.

## Honest limitations

- The free mirror is **5 calls/day per IP**. That is enough to evaluate the
  output shape, not to run a production agent; use the free key or the paid
  rail for that.
- Free mirrors are previews of the paid tools. Do not assume identical payloads
  or limits.
- The paid `/api/x402/*` endpoints are not called by `workflow`. They return
  HTTP 402 until a caller pays with x402 v2, Tempo MPP or an `x-pluck-key`.
- The starter does not batch requests, retry, cache, or manage a wallet.
- Latency and scores vary by request; the numbers above are one capture, not a
  benchmark.
- MCP tool count and schemas can change. The printed count is live, not fixed.
- Not affiliated with Pluck or EZO Labs. Pluck's terms and pricing govern use of
  its API.

## Tests

```bash
python3 -m unittest discover -s tests -t . -v
```

12 tests, no external network: URL building, x402 header decoding, MCP text
parsing, hook ranking, title trimming, SSE parsing, brief formatting, and a
local mock server that asserts the workflow makes exactly five calls.

## License

MIT. See [LICENSE](LICENSE).
