<p align="center">
  <img src="docs/images/logo.png" alt="VasttrafikT" width="200">
</p>

# VasttrafikT

Telegram bot and Mini App for Västtrafik public transit in Gothenburg, Sweden.

- Bot: [@vasttrafikt_bot](https://t.me/vasttrafikt_bot)
- Mini App: [vtt.tdwg.fi](https://vtt.tdwg.fi)

---

## Features

- **Departure boards** — real-time departures for any stop, with list and table views
- **Journey planner** — plan trips from A to B with connection details and timing
- **Inline queries** — search stops and plan trips from any Telegram chat without opening the bot
- **Telegram Mini App** — full SPA with stop search, departure boards, and journey planner, opened directly inside Telegram

## Bot Commands

| Command | Alias | Description |
|---------|-------|-------------|
| `/start` | | Welcome message with Mini App button |
| `/help` | | Show usage instructions |
| `/avgang <stop>` | `/a` | Show real-time departures for a stop |
| `/resa <from> till <to>` | `/r` | Plan a journey between two stops |
| `/donate` | | Support the developer (Ko-fi) |
| `/crypto` | | Crypto donation addresses |

The `/resa` command understands several separators: `till`, `->`, `-`, `to`. If the stop name contains multiple matches, the bot presents an inline selection list.

## Inline Queries

Type `@vasttrafikt_bot` in any Telegram chat:

- **`@vasttrafikt_bot centralstationen`** — searches stops by name; selecting a result immediately loads live departures into the shared message
- **`@vasttrafikt_bot Haga till Lindholmen`** — detects the journey pattern and returns up to three departure options with transfer count and timing

Inline results include Refresh, Later, and table/list toggle buttons that update the message in place.

## Mini App

The Mini App at [vtt.tdwg.fi](https://vtt.tdwg.fi) is a vanilla JavaScript SPA served as a Telegram Web App. It is accessible both inside Telegram (via the menu button or the `/start` keyboard) and as a standalone web page.

Views:

- **Search** — autocomplete stop search, opens the departure board for the selected stop
- **Departures** — live departure board with line colors, platform, and real-time delay indicators
- **Journey** — origin/destination search with date and time pickers, renders step-by-step leg details
- **Donate** — Ko-fi and crypto donation options

Hash-based routing (`#/departures/STOP_GID`) allows the bot to link directly to specific departure boards.

## Architecture

```
vtt-public/
├── bot.py              # Telegram bot + aiohttp REST API server
├── webapp/             # Telegram Mini App (static SPA)
│   ├── index.html
│   ├── css/            # variables, base, components, views
│   └── js/
│       ├── app.js      # Hash router and view lifecycle
│       ├── api.js      # REST API client
│       ├── telegram.js # Telegram WebApp SDK wrapper
│       ├── storage.js  # LocalStorage helpers
│       └── views/      # search, departures, journey, donate
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

`bot.py` runs two things in a single process:

1. A `python-telegram-bot` application handling commands, inline queries, and callback queries
2. An `aiohttp` web server on port 8080 serving both the REST API (`/api/*`) and the static webapp (`/`)

The REST API endpoints are:

| Endpoint | Description |
|----------|-------------|
| `GET /api/stops?q=<query>` | Search stops by name |
| `GET /api/departures/<gid>` | Live departures for a stop |
| `GET /api/journeys?from=<gid>&to=<gid>` | Journey options between two stops |
| `GET /api/health` | Health check |

## Tech Stack

- **Python 3.12** — asyncio throughout, single-process concurrency
- **aiohttp 3.9** — async HTTP client (Västtrafik API) and web server (REST API + static files)
- **python-telegram-bot 21.3** — bot framework with job queue
- **aiohttp-cors** — CORS headers for the REST API
- **Vanilla JavaScript** (ES modules, no framework) — Mini App SPA
- **Docker** — single container, Python 3.12 Alpine base image
- **Traefik** — reverse proxy with automatic Let's Encrypt TLS

## Setup / Self-hosting

**1. Get API credentials**

- Telegram bot token: create a bot via [@BotFather](https://t.me/BotFather)
- Västtrafik API credentials: register at [developer.vasttrafik.se](https://developer.vasttrafik.se) and create an application with access to *Planera Resa v4*

**2. Configure environment**

Copy `.env` and fill in your values:

```bash
cp .env .env.local
```

```env
BOT_TOKEN=your-telegram-bot-token-here
VASTTRAFIK_CLIENT_ID=your-vasttrafik-client-id
VASTTRAFIK_CLIENT_SECRET=your-vasttrafik-client-secret
```

**3. Run with Docker Compose**

The included `docker-compose.yml` is configured for a Traefik setup. For a standalone deployment, replace the labels section with a simple port mapping:

```yaml
ports:
  - "8080:8080"
```

Then start:

```bash
docker compose up -d
```

The bot starts polling and the web server is available on port 8080. The Mini App URL defaults to `https://vtt.tdwg.fi` — override it with the `MINI_APP_URL` environment variable to point to your own deployment.

## API Integration

VasttrafikT uses the **Västtrafik Planera Resa v4** API (`https://ext-api.vasttrafik.se/pr/v4`).

Authentication uses OAuth2 client credentials flow: `bot.py` fetches a bearer token on startup and transparently refreshes it before expiry. The token is cached in memory — no database or persistent storage required.

Endpoints used:

- `GET /locations/by-text` — stop search
- `GET /stop-areas/{gid}/departures` — live departures
- `GET /journeys` — trip planning

## Screenshots

### Telegram Bot

<p align="center">
  <img src="docs/images/inline-query.png" alt="Inline query with journey results" width="350">
  <img src="docs/images/bot-table-view.jpg" alt="Departure board in table view" width="350">
</p>

*Left: Inline query showing journey results and stop suggestions. Right: Departure board in compact table view with real-time indicators.*

### Mini App

<p align="center">
  <img src="docs/images/miniapp-home.jpg" alt="Mini App home screen" width="280">
  <img src="docs/images/miniapp-departures.jpg" alt="Mini App departure board" width="280">
</p>

*Left: Mini App home with stop search. Right: Live departure board with line colors, platforms, and delay tracking.*

## Donations

If VTT-Bot saved you some time or annoyance, a small tip is very welcome.

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/B0B11SS684)

### Buy me a Lambo

[![Buy me a Lambo](https://matinen.com/images/lambo-badge.png)](https://matinen.com/lambo.html)

Prefer crypto? Pick a chain and copy the address:

**Bitcoin (BTC)**
```
bc1qqtsutnq3fcmxqjl5487yl4xrxxlqn5mwfk3xqq
```

**Ethereum (ETH)**
```
0xE9F90c7af7b39D416A34039302258A45CAC05Cdb
```

**Solana (SOL)**
```
TmzoiT1FnewedWEPza8BzQVuGuNhdFi45NBDpJU9qbT
```

**Cardano (ADA)**
```
addr1qyyjvem0453rq9jz8s536nd3k63x2gmlk2we6eh24rn2nfy6hyw6g9meark9yuc7ad8c029jdjdc54rntd46mug6qn0qsk28y9
```

**Tron (TRX)**
```
TFeT7yXCXXVvP1k8xrGmkczgDiG3z3XroT
```

**Dogecoin (DOGE)**
```
D67WrLjuz5xwU8Qr8FjAEZKhyZCgoknBCA
```

**Toncoin (TON)**
```
UQCQG0tHsfyWQKII21MJuYvVwkRmfuXmZNAW-mHIr6FqLB8q
```

**Monero (XMR)**
```
49DqcTdSUUiQXnBWFRanyeBJMFLuUF6Vu5tuPCZQ45rUC26TMkMjkxf56d47z25umxDhtn4apdSo6NWMX9wrQVY53RaqyYA
```

## License

MIT — see [LICENSE](LICENSE).
