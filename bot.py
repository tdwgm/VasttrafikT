#!/usr/bin/env python3
"""
Västtrafik Telegram Bot + Mini App API
- /start - Welcome message with Mini App button
- /avgång <hållplats> - Search and show departures
- Inline mode: @bot <search> - Search stops from any chat
- REST API for Mini App (/api/stops, /api/departures, /api/journeys)

Version: 2.0.0 - 2026-02-07 - Added REST API for Mini App
"""

import os
import logging
import asyncio
import aiohttp
from aiohttp import web
import aiohttp_cors
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from dateutil import parser as date_parser
from typing import Optional
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputTextMessageContent,
    WebAppInfo
)
from telegram.ext import (
    Application,
    CommandHandler,
    InlineQueryHandler,
    ChosenInlineResultHandler,
    CallbackQueryHandler,
    ContextTypes
)
from telegram.constants import ParseMode
from telegram.error import BadRequest

# Logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Configuration
BOT_TOKEN = os.environ.get('BOT_TOKEN', '')
VT_CLIENT_ID = os.environ.get('VASTTRAFIK_CLIENT_ID', '')
VT_CLIENT_SECRET = os.environ.get('VASTTRAFIK_CLIENT_SECRET', '')
MINI_APP_URL = os.environ.get('MINI_APP_URL', 'https://vtt.tdwg.fi')
VT_TOKEN_URL = 'https://ext-api.vasttrafik.se/token'
VT_API_BASE = 'https://ext-api.vasttrafik.se/pr/v4'
API_PORT = int(os.environ.get('API_PORT', '8080'))

# Token cache
_token_cache = {'token': None, 'expires': 0}


async def get_vt_token() -> Optional[str]:
    """Get or refresh Västtrafik API token."""
    global _token_cache

    now = datetime.now().timestamp()
    if _token_cache['token'] and _token_cache['expires'] > now + 60:
        return _token_cache['token']

    try:
        auth = aiohttp.BasicAuth(VT_CLIENT_ID, VT_CLIENT_SECRET)
        async with aiohttp.ClientSession() as session:
            async with session.post(
                VT_TOKEN_URL,
                auth=auth,
                data={'grant_type': 'client_credentials'},
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    _token_cache['token'] = data['access_token']
                    _token_cache['expires'] = now + data.get('expires_in', 3600)
                    return _token_cache['token']
    except Exception as e:
        logger.error(f"Token error: {e}")
    return None


async def search_stops(query: str) -> list:
    """Search for stops via Västtrafik API."""
    token = await get_vt_token()
    if not token:
        return []

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{VT_API_BASE}/locations/by-text",
                params={'q': query, 'limit': 10, 'types': 'stoparea'},
                headers={'Authorization': f'Bearer {token}'}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get('results', [])
    except Exception as e:
        logger.error(f"Search error: {e}")
    return []


async def get_departures(gid: str, limit: int = 10) -> list:
    """Get departures for a stop."""
    token = await get_vt_token()
    if not token:
        return []

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{VT_API_BASE}/stop-areas/{gid}/departures",
                params={'limit': limit, 'timeSpanInMinutes': 60},
                headers={'Authorization': f'Bearer {token}'}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get('results', [])
    except Exception as e:
        logger.error(f"Departures error: {e}")
    return []


def get_stop_name_from_departures(departures: list) -> str:
    """Extract stop name from departures response."""
    if departures and len(departures) > 0:
        stop_point = departures[0].get('stopPoint', {})
        name = stop_point.get('name', '')
        if name:
            return name
    return "Hållplats"


def parse_departure(dep):
    """Parse a departure into components."""
    service = dep.get('serviceJourney', {})
    line = service.get('line', {})
    line_name = line.get('shortName', line.get('name', '?'))
    direction = service.get('direction', '')
    transport_mode = line.get('transportMode', '')

    planned = dep.get('plannedTime', '')
    estimated = dep.get('estimatedTime', '')

    time_str = estimated or planned
    if time_str:
        try:
            dt = datetime.fromisoformat(time_str.replace('Z', '+00:00'))
            now = datetime.now(dt.tzinfo)
            diff = int((dt - now).total_seconds() / 60)
            if diff <= 0:
                time_display = "Nu"
            elif diff < 60:
                time_display = f"{diff} min"
            else:
                time_display = dt.strftime('%H:%M')
        except:
            time_display = time_str[:5]
    else:
        time_display = "?"

    is_realtime = bool(estimated)

    emoji = {
        'bus': '🚌',
        'tram': '🚊',
        'train': '🚆',
        'ferry': '⛴',
    }.get(transport_mode, '🚌')

    return {
        'line': line_name,
        'direction': direction,
        'time': time_display,
        'realtime': is_realtime,
        'emoji': emoji
    }


def format_departures(stop_name: str, departures: list) -> str:
    """Format departures as a nice message."""
    if not departures:
        return f"🚏 *{escape_md(stop_name)}*\n\n_Inga avgångar hittades_"

    lines = [f"🚏 *{escape_md(stop_name)}*\n"]

    for dep in departures[:10]:
        d = parse_departure(dep)
        rt = " ⏱" if d['realtime'] else ""
        lines.append(f"{d['emoji']} *{escape_md(d['line'])}* → {escape_md(d['direction'])}")
        lines.append(f"    └ {escape_md(d['time'])}{rt}")

    return "\n".join(lines)


def format_departures_table(stop_name: str, departures: list) -> str:
    """Format departures as a code block table."""
    if not departures:
        return f"🚏 *{escape_md(stop_name)}*\n\n_Inga avgångar hittades_"

    lines = [
        f"🚏 *{escape_md(stop_name)}*\n",
        "```",
        "Linje  Destination            Avgår",
        "─────────────────────────────────────"
    ]

    for dep in departures[:10]:
        d = parse_departure(dep)
        direction = d['direction']
        if len(direction) > 20:
            direction = direction[:18] + '..'

        rt = "*" if d['realtime'] else " "
        line_col = f"{d['line']:>5}"
        dest_col = f"{direction:<20}"
        time_col = f"{d['time']:>6}"

        lines.append(f"{line_col}  {dest_col} {time_col}{rt}")

    lines.append("```")
    lines.append("_\\* \\= realtid_")

    return "\n".join(lines)


def format_journeys_table(journeys: list, header: str = "") -> str:
    """Format journeys as a code block table."""
    lines = [
        header if header else "🚆 *Reseförslag*\n",
        "```",
        "Avgår  Ankommer  Tid     Byten",
        "──────────────────────────────"
    ]
    for j in journeys[:5]:
        legs = j.get('tripLegs', [])
        if not legs:
            continue
        first_leg = legs[0]
        last_leg = legs[-1]
        try:
            dep = date_parser.parse(first_leg['origin']['plannedTime']).strftime('%H:%M')
            arr = date_parser.parse(last_leg['destination']['plannedTime']).strftime('%H:%M')
            duration = date_parser.parse(last_leg['destination']['plannedTime']) - date_parser.parse(first_leg['origin']['plannedTime'])
            dur_min = int(duration.total_seconds() / 60)
            dur_str = f"{dur_min}min" if dur_min < 60 else f"{dur_min // 60}h{dur_min % 60:02d}"
        except:
            dep = "?"
            arr = "?"
            dur_str = "?"
        transport_legs = [l for l in legs if l.get('serviceJourney')]
        changes = max(0, len(transport_legs) - 1)
        lines.append(f"{dep}   {arr}     {dur_str:<7} {changes}")
    lines.append("```")
    return "\n".join(lines)


async def _edit_or_reply(update, context, text, is_callback, msg=None, reply_markup=None, parse_mode=ParseMode.MARKDOWN_V2):
    """Edit inline or regular message, or edit a reply message."""
    try:
        if is_callback:
            query = update.callback_query
            if query.inline_message_id:
                kwargs = {'inline_message_id': query.inline_message_id, 'parse_mode': parse_mode}
                if reply_markup:
                    kwargs['reply_markup'] = reply_markup
                await context.bot.edit_message_text(text, **kwargs)
            else:
                await query.edit_message_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
        else:
            await msg.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise


def escape_md(text: str) -> str:
    """Escape markdown v2 special characters."""
    if not text:
        return ""
    chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for c in chars:
        text = text.replace(c, f'\\{c}')
    return text


# ==================== Handlers ====================

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    keyboard = [
        [InlineKeyboardButton("🚏 Avgångar & Reseplaneraren", web_app=WebAppInfo(url=MINI_APP_URL))],
        [InlineKeyboardButton("ℹ️ Hjälp", callback_data="help")],
        [InlineKeyboardButton("💛 Donations", web_app=WebAppInfo(url=f"{MINI_APP_URL}#/donate"))]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        "👋 *Välkommen till VästtrafikT\\!*\n"
        "_Den inofficiella Västtrafik Telegram appen\\._\n\n"
        "🚏 Sök hållplatser och se avgångar i realtid\n"
        "🗺️ Planera din resa från A till B\n\n"
        "*Kommandon:*\n"
        "• `/avgang hållplats` \\- Visa avgångar\n"
        "• `/a` \\- Kortkommando\n"
        "• `/resa Från till Mål` \\- Planera resa\n"
        "• `/r` \\- Kortkommando\n"
        "• `/help` \\- Visa hjälp\n"
        "• `/donate` \\- Stöd utvecklaren\n\n"
        "*Inline\\-sök:*\n"
        "• `@vasttrafikt_bot hållplatsnamn` \\- Sök avgångar\n"
        "• `@vasttrafikt_bot Från till Mål` \\- Snabb resa\n\n"
        "Eller välj nedan:",
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN_V2
    )


HELP_TEXT = (
    "🔍 *Så använder du boten:*\n\n"
    "*Kommandon:*\n"
    "• `/avgang hållplats` \\- Visa avgångar\n"
    "• `/a` \\- Kortkommando\n"
    "• `/resa Från till Mål` \\- Planera resa\n"
    "• `/r` \\- Kortkommando\n"
    "• `/help` \\- Visa hjälp\n"
    "• `/donate` \\- Stöd utvecklaren\n"
    "• `/crypto` \\- Crypto\\-donationer\n\n"
    "*Inline\\-sök:*\n"
    "Skriv `@vasttrafikt_bot` följt av:\n"
    "• Hållplatsnamn \\- för avgångar\n"
    "• `Från till Mål` \\- för reseförslag\n\n"
    "*Appen:*\n"
    "Tryck på menyknappen för sök, avgångar och reseplanerare\\."
)


async def help_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle help button."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(HELP_TEXT, parse_mode=ParseMode.MARKDOWN_V2)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    await update.message.reply_text(HELP_TEXT, parse_mode=ParseMode.MARKDOWN_V2)


async def donate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /donate command."""
    await update.message.reply_text(
        "☕ *Stöd utvecklaren\\!*\n\n"
        "Gillar du boten? Bjud på en kaffe\\!\n\n"
        "👉 [Ko\\-fi](https://ko-fi.com/B0B11SS684)\n\n"
        "💰 Crypto? Skriv `/crypto`",
        parse_mode=ParseMode.MARKDOWN_V2,
        disable_web_page_preview=True
    )


async def crypto_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /crypto command."""
    await update.message.reply_text(
        "💰 *Crypto\\-donationer*\n\n"
        "Tryck på en adress för att kopiera:\n\n"
        "🟠 *BTC*\n`bc1qqtsutnq3fcmxqjl5487yl4xrxxlqn5mwfk3xqq`\n\n"
        "🔷 *ETH*\n`0xE9F90c7af7b39D416A34039302258A45CAC05Cdb`\n\n"
        "🟣 *SOL*\n`TmzoiT1FnewedWEPza8BzQVuGuNhdFi45NBDpJU9qbT`\n\n"
        "🔵 *ADA*\n`addr1qyyjvem0453rq9jz8s536nd3k63x2gmlk2we6eh24rn2nfy6hyw6g9meark9yuc7ad8c029jdjdc54rntd46mug6qn0qsk28y9`\n\n"
        "🔴 *TRX*\n`TFeT7yXCXXVvP1k8xrGmkczgDiG3z3XroT`\n\n"
        "🐕 *DOGE*\n`D67WrLjuz5xwU8Qr8FjAEZKhyZCgoknBCA`\n\n"
        "💎 *TON*\n`UQCQG0tHsfyWQKII21MJuYvVwkRmfuXmZNAW\\-mHIr6FqLB8q`\n\n"
        "⬛ *XMR*\n`49DqcTdSUUiQXnBWFRanyeBJMFLuUF6Vu5tuPCZQ45rUC26TMkMjkxf56d47z25umxDhtn4apdSo6NWMX9wrQVY53RaqyYA`",
        parse_mode=ParseMode.MARKDOWN_V2
    )


async def departure_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /avgång command."""
    if not context.args:
        await update.message.reply_text(
            "❌ Ange en hållplats\\.\n\nExempel: `/avgang Centralstationen`",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        return

    query = ' '.join(context.args)
    await update.message.chat.send_action('typing')

    # Search for stop
    stops = await search_stops(query)

    if not stops:
        await update.message.reply_text(
            f"❌ Hittade ingen hållplats: _{escape_md(query)}_",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        return

    # If multiple stops, show selection
    if len(stops) > 1:
        keyboard = []
        for stop in stops[:5]:
            keyboard.append([InlineKeyboardButton(
                f"🚏 {stop['name']}",
                callback_data=f"dep:{stop['gid']}"
            )])
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            f"🔍 Hittade {len(stops)} hållplatser\\. Välj en:",
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN_V2
        )
        return

    # Single stop - show departures
    stop = stops[0]
    departures = await get_departures(stop['gid'])

    # Add buttons
    dep_url = f"{MINI_APP_URL}#/departures/{stop['gid']}"
    keyboard = [
        [InlineKeyboardButton("🔄 Uppdatera", callback_data=f"dep:{stop['gid']}:list"),
         InlineKeyboardButton("📊 Tabellvy", callback_data=f"dep:{stop['gid']}:table")],
        [InlineKeyboardButton("🌐 Öppna tavla", url=dep_url)]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        format_departures(stop['name'], departures),
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN_V2
    )


async def departure_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle departure selection/refresh."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(':')
    gid = parts[1]
    view = parts[2] if len(parts) > 2 else 'list'  # 'list' or 'table'

    # Get departures
    departures = await get_departures(gid)
    stop_name = get_stop_name_from_departures(departures)

    dep_url = f"{MINI_APP_URL}#/departures/{gid}"

    # Toggle button based on current view
    if view == 'table':
        text = format_departures_table(stop_name, departures)
        toggle_btn = InlineKeyboardButton("📝 Listvy", callback_data=f"dep:{gid}:list")
    else:
        text = format_departures(stop_name, departures)
        toggle_btn = InlineKeyboardButton("📊 Tabellvy", callback_data=f"dep:{gid}:table")

    keyboard = [
        [InlineKeyboardButton("🔄 Uppdatera", callback_data=f"dep:{gid}:{view}"), toggle_btn],
        [InlineKeyboardButton("🌐 Öppna tavla", url=dep_url)]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # Handle both inline and regular messages
    try:
        if query.inline_message_id:
            await context.bot.edit_message_text(
                text,
                inline_message_id=query.inline_message_id,
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN_V2
            )
        else:
            await query.edit_message_text(
                text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN_V2
            )
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise


async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline queries (@bot search)."""
    query = update.inline_query.query

    # Show welcome menu when no query
    if len(query) < 2:
        welcome_text = (
            "👋 *VästtrafikT*\n"
            "_Den inofficiella Västtrafik Telegram appen\\._\n\n"
            "🚏 Sök hållplatser och se avgångar i realtid\n"
            "🗺️ Planera din resa från A till B\n\n"
            "*Kommandon:*\n"
            "• `/avgang hållplats` \\| `/a`\n"
            "• `/resa Från till Mål` \\| `/r`\n"
            "• `/help`\n\n"
            "*Inline\\-sök:*\n"
            "• `@vasttrafikt_bot hållplatsnamn`\n"
            "• `@vasttrafikt_bot Från till Mål`"
        )
        results = [
            InlineQueryResultArticle(
                id="search_stop",
                title="👋 VästtrafikT",
                description="Den inofficiella Västtrafik Telegram appen",
                input_message_content=InputTextMessageContent(
                    message_text=welcome_text,
                    parse_mode=ParseMode.MARKDOWN_V2
                ),
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔍 Sök hållplats", switch_inline_query_current_chat="")]
                ])
            ),
            InlineQueryResultArticle(
                id="help",
                title="🚏 Sök hållplats",
                description="Skriv hållplatsnamn för att söka avgångar",
                input_message_content=InputTextMessageContent(
                    message_text="🔍 Skriv `@vasttrafikt_bot hållplatsnamn` för att söka avgångar",
                    parse_mode=ParseMode.MARKDOWN_V2
                ),
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔍 Sök hållplats", switch_inline_query_current_chat="")]
                ])
            )
        ]
        button = InlineQueryResultsButton(
            text="🗺️ Öppna Reseplaneraren",
            web_app=WebAppInfo(url=f"{MINI_APP_URL}?view=journey")
        )
        await update.inline_query.answer(results, cache_time=60, button=button)
        return

    # Check if this is a trip query (contains separator or multiple words)
    trip_parts = None
    for separator in [' till ', ' -> ', ' - ', ' to ']:
        if separator in query.lower():
            idx = query.lower().index(separator)
            trip_parts = (query[:idx].strip(), query[idx + len(separator):].strip())
            break

    # No separator found — if 2+ words, treat last word as destination
    if not trip_parts and ' ' in query.strip():
        words = query.strip().rsplit(' ', 1)
        if len(words[0]) >= 2 and len(words[1]) >= 2:
            trip_parts = (words[0], words[1])

    # Trip planning mode
    if trip_parts and trip_parts[0] and trip_parts[1]:
        from_query, to_query = trip_parts
        from_stops = await search_stops(from_query)
        to_stops = await search_stops(to_query)

        if from_stops and to_stops:
            from_stop = from_stops[0]
            to_stop = to_stops[0]

            journeys = await get_journeys(from_stop['gid'], to_stop['gid'])

            results = []
            if journeys:
                for i, j in enumerate(journeys[:3]):
                    text = f"🗺️ *{escape_md(from_stop['name'])} → {escape_md(to_stop['name'])}*\n\n{format_journey(j)}"
                    legs = j.get('tripLegs', [])
                    first_leg = legs[0] if legs else {}
                    last_leg = legs[-1] if legs else {}

                    try:
                        dep = date_parser.parse(first_leg.get('origin', {}).get('plannedTime', '')).strftime('%H:%M')
                        arr = date_parser.parse(last_leg.get('destination', {}).get('plannedTime', '')).strftime('%H:%M')
                        title = f"🚆 {dep} → {arr}"
                    except:
                        title = f"🚆 Resa {i + 1}"

                    transport_legs = [l for l in legs if l.get('serviceJourney')]
                    changes = max(0, len(transport_legs) - 1)

                    results.append(InlineQueryResultArticle(
                        id=f"trip_{from_stop['gid']}_{to_stop['gid']}_{i}",
                        title=title,
                        description=f"{from_stop['name']} → {to_stop['name']} · {changes} byten",
                        input_message_content=InputTextMessageContent(
                            message_text=text,
                            parse_mode=ParseMode.MARKDOWN_V2
                        ),
                        reply_markup=InlineKeyboardMarkup([
                            [InlineKeyboardButton("🔄 Uppdatera", callback_data=f"resa:refresh:{from_stop['gid']}:{to_stop['gid']}:list"),
                             InlineKeyboardButton("⏰ Senare", callback_data=f"resa:later:{from_stop['gid']}:{to_stop['gid']}::list")],  # empty ts = search from now
                            [InlineKeyboardButton("🌐 Reseplaneraren", url=f"{MINI_APP_URL}#/journey")]
                        ])
                    ))
            else:
                results.append(InlineQueryResultArticle(
                    id="no_trips",
                    title="❌ Inga resor hittades",
                    description=f"{from_stop['name']} → {to_stop['name']}",
                    input_message_content=InputTextMessageContent(
                        message_text=f"❌ Inga resor hittades: {escape_md(from_stop['name'])} → {escape_md(to_stop['name'])}",
                        parse_mode=ParseMode.MARKDOWN_V2
                    )
                ))

            # Also show destination stop results for departures
            for stop in to_stops[:3]:
                gid = stop['gid']
                name = stop['name']
                dep_url = f"{MINI_APP_URL}#/departures/{gid}"
                results.append(InlineQueryResultArticle(
                    id=f"stop_{gid}",
                    title=f"🚏 {name}",
                    description="Visa avgångar",
                    input_message_content=InputTextMessageContent(
                        message_text=f"🚏 *{escape_md(name)}*",
                        parse_mode=ParseMode.MARKDOWN_V2
                    ),
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("📋 Visa avgångar", callback_data=f"dep:{gid}:list"),
                         InlineKeyboardButton("📊 Tabell", callback_data=f"dep:{gid}:table")],
                        [InlineKeyboardButton("🌐 Öppna tavla", url=dep_url)]
                    ])
                ))

            await update.inline_query.answer(results, cache_time=30)
            return

    # Single stop search (departures) — original behavior
    stops = await search_stops(query)

    results = []
    for i, stop in enumerate(stops[:10]):
        gid = stop['gid']
        name = stop['name']
        dep_url = f"{MINI_APP_URL}#/departures/{gid}"

        results.append(InlineQueryResultArticle(
            id=gid,
            title=f"🚏 {name}",
            description="Tryck för att visa avgångar",
            input_message_content=InputTextMessageContent(
                message_text=f"🚏 *{escape_md(name)}*",
                parse_mode=ParseMode.MARKDOWN_V2
            ),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📋 Visa avgångar", callback_data=f"dep:{gid}:list"),
                 InlineKeyboardButton("📊 Tabell", callback_data=f"dep:{gid}:table")],
                [InlineKeyboardButton("🌐 Öppna tavla", url=dep_url)]
            ])
        ))

    await update.inline_query.answer(results, cache_time=30)


async def chosen_inline_result(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Auto-load departures when user selects an inline result."""
    result = update.chosen_inline_result
    gid = result.result_id
    inline_message_id = result.inline_message_id

    if not inline_message_id or gid in ("help", "search_stop", "no_trips") or gid.startswith("trip_"):
        return

    # Get departures
    departures = await get_departures(gid)
    stop_name = get_stop_name_from_departures(departures)

    dep_url = f"{MINI_APP_URL}#/departures/{gid}"
    keyboard = [
        [InlineKeyboardButton("🔄 Uppdatera", callback_data=f"dep:{gid}:list"),
         InlineKeyboardButton("📊 Tabellvy", callback_data=f"dep:{gid}:table")],
        [InlineKeyboardButton("🌐 Öppna tavla", url=dep_url)]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    try:
        await context.bot.edit_message_text(
            format_departures(stop_name, departures),
            inline_message_id=inline_message_id,
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN_V2
        )
    except Exception as e:
        logger.error(f"Failed to edit inline message: {e}")


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log errors."""
    logger.error(f"Update {update} caused error {context.error}")



# ==================== RESA (Trip Planning) ====================

async def get_journeys(origin_gid: str, dest_gid: str, date_time: str = None, limit: int = 3) -> list:
    """Hämta reseförslag från Västtrafik API."""
    token = await get_vt_token()
    if not token:
        return []

    params = {
        'originGid': origin_gid,
        'destinationGid': dest_gid,
        'limit': limit
    }
    if date_time:
        params['dateTime'] = date_time

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{VT_API_BASE}/journeys",
                params=params,
                headers={'Authorization': f'Bearer {token}'}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get('results', [])
                else:
                    logger.error(f"Journey API error: {resp.status}")
    except Exception as e:
        logger.error(f"Journey error: {e}")
    return []


def format_journey(journey: dict) -> str:
    """Formatera en resa till snygg text."""
    legs = journey.get('tripLegs', [])
    if not legs:
        return "_Ingen reseinformation_"

    first_leg = legs[0]
    last_leg = legs[-1]
    
    try:
        dep_time = date_parser.parse(first_leg.get('origin', {}).get('plannedTime', ''))
        arr_time = date_parser.parse(last_leg.get('destination', {}).get('plannedTime', ''))
        duration = arr_time - dep_time
        duration_min = int(duration.total_seconds() / 60)
        duration_str = f"{duration_min} min" if duration_min < 60 else f"{duration_min // 60}h {duration_min % 60}min"
    except:
        duration_str = "?"

    transport_legs = [l for l in legs if l.get('serviceJourney')]
    changes = max(0, len(transport_legs) - 1)
    
    lines = [f"⏱ *{duration_str}* \\| 🔄 {changes} byten\n"]

    for leg in legs:
        origin = leg.get('origin', {})
        dest = leg.get('destination', {})
        service = leg.get('serviceJourney', {})
        
        origin_name = origin.get('stopPoint', {}).get('name', origin.get('name', '?'))
        dest_name = dest.get('stopPoint', {}).get('name', dest.get('name', '?'))
        
        try:
            dep = date_parser.parse(origin.get('plannedTime', '')).strftime('%H:%M')
            arr = date_parser.parse(dest.get('plannedTime', '')).strftime('%H:%M')
        except:
            dep = "?"
            arr = "?"

        if service:
            line = service.get('line', {})
            line_name = line.get('shortName', line.get('name', '?'))
            direction = service.get('direction', '')
            transport_mode = line.get('transportMode', 'bus')
            
            emoji = {'bus': '🚌', 'tram': '🚊', 'train': '🚆', 'ferry': '⛴', 'walk': '🚶'}.get(transport_mode, '🚌')
            
            lines.append(f"{emoji} *{escape_md(line_name)}* → {escape_md(direction)}")
            lines.append(f"    {dep} {escape_md(origin_name)}")
            lines.append(f"    {arr} {escape_md(dest_name)}")
        else:
            lines.append(f"🚶 Gå till {escape_md(dest_name)}")

    return "\n".join(lines)


async def resa_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /resa command - trip planning."""
    if not context.args:
        await update.message.reply_text(
            "❌ Ange start och mål\\.\n\nExempel: `/resa Centralstationen till Lindholmen`",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        return

    query = ' '.join(context.args)
    
    parts = None
    for separator in [' till ', ' -> ', ' - ', ' to ']:
        if separator in query.lower():
            idx = query.lower().index(separator)
            parts = (query[:idx].strip(), query[idx + len(separator):].strip())
            break

    # No separator found — if 2+ words, treat last word as destination
    if not parts and ' ' in query.strip():
        words = query.strip().rsplit(' ', 1)
        if len(words[0]) >= 2 and len(words[1]) >= 2:
            parts = (words[0], words[1])

    if not parts or not parts[0] or not parts[1]:
        await update.message.reply_text(
            "❌ Kunde inte tolka start och mål\\.\n\nExempel: `/resa Centralstationen till Lindholmen`",
            parse_mode=ParseMode.MARKDOWN_V2
        )
        return

    from_query, to_query = parts
    await update.message.chat.send_action('typing')

    from_stops = await search_stops(from_query)
    to_stops = await search_stops(to_query)

    if not from_stops:
        await update.message.reply_text(f"❌ Hittade ingen hållplats: _{escape_md(from_query)}_", parse_mode=ParseMode.MARKDOWN_V2)
        return

    if not to_stops:
        await update.message.reply_text(f"❌ Hittade ingen hållplats: _{escape_md(to_query)}_", parse_mode=ParseMode.MARKDOWN_V2)
        return

    if len(from_stops) > 1:
        context.user_data['resa_to_query'] = to_query
        context.user_data['resa_to_stops'] = to_stops
        
        keyboard = [[InlineKeyboardButton(f"🚏 {stop['name']}", callback_data=f"resa:from:{stop['gid']}")] for stop in from_stops[:5]]
        await update.message.reply_text(f"🔍 Varifrån?\\nHittade {len(from_stops)} hållplatser\\.", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
        return

    if len(to_stops) > 1:
        context.user_data['resa_from_gid'] = from_stops[0]['gid']
        context.user_data['resa_from_name'] = from_stops[0]['name']
        
        keyboard = [[InlineKeyboardButton(f"🚏 {stop['name']}", callback_data=f"resa:to:{stop['gid']}")] for stop in to_stops[:5]]
        await update.message.reply_text(f"🔍 Vart ska du?\\nHittade {len(to_stops)} hållplatser\\.", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN_V2)
        return

    await do_journey_search(update, context, from_stops[0]['gid'], from_stops[0]['name'], to_stops[0]['gid'], to_stops[0]['name'])


async def resa_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle resa callbacks."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(':')
    action = parts[1]

    if action == 'from':
        from_gid = parts[2]
        to_stops = context.user_data.get('resa_to_stops', [])
        
        if len(to_stops) > 1:
            context.user_data['resa_from_gid'] = from_gid
            keyboard = [[InlineKeyboardButton(f"🚏 {stop['name']}", callback_data=f"resa:to:{stop['gid']}")] for stop in to_stops[:5]]
            await query.edit_message_text("🔍 Vart ska du?", reply_markup=InlineKeyboardMarkup(keyboard))
            return
        
        to_gid = to_stops[0]['gid'] if to_stops else ''
        to_name = to_stops[0]['name'] if to_stops else ''
        await do_journey_search(update, context, from_gid, '', to_gid, to_name, is_callback=True)

    elif action == 'to':
        to_gid = parts[2]
        from_gid = context.user_data.get('resa_from_gid', '')
        await do_journey_search(update, context, from_gid, '', to_gid, '', is_callback=True)

    elif action == 'refresh':
        view = parts[4] if len(parts) > 4 else 'list'
        await do_journey_search(update, context, parts[2], '', parts[3], '', is_callback=True, view=view)

    elif action == 'later':
        # Format: resa:later:{from}:{to}:{unix_ts}:{view}
        search_time = None
        view = 'list'
        if len(parts) > 4 and parts[4]:
            try:
                dt = datetime.fromtimestamp(int(parts[4]), tz=ZoneInfo('Europe/Stockholm'))
                search_time = (dt + timedelta(minutes=1)).isoformat()
            except:
                pass
        if len(parts) > 5:
            view = parts[5]
        await do_journey_search(update, context, parts[2], '', parts[3], '', is_callback=True, search_time=search_time, view=view)

    elif action == 'toggle':
        view = parts[4] if len(parts) > 4 else 'list'
        await do_journey_search(update, context, parts[2], '', parts[3], '', is_callback=True, view=view)


async def do_journey_search(update: Update, context: ContextTypes.DEFAULT_TYPE,
                           from_gid: str, from_name: str, to_gid: str, to_name: str,
                           is_callback: bool = False, search_time: str = None,
                           view: str = 'list'):
    """Utför resökning och visa resultat."""
    
    msg = None
    if is_callback:
        await _edit_or_reply(update, context, "🔄 Söker resor\\.\\.\\.", is_callback=True)
    else:
        msg = await update.message.reply_text("🔄 Söker resor\\.\\.\\.", parse_mode=ParseMode.MARKDOWN_V2)

    journeys = await get_journeys(from_gid, to_gid, search_time)

    if not journeys:
        await _edit_or_reply(update, context, "❌ Inga resor hittades\\.", is_callback=is_callback, msg=msg)
        return

    # Store/retrieve stop names in user_data for callbacks
    if from_name and to_name:
        context.user_data['resa_route'] = {'from': from_name, 'to': to_name,
                                            'from_gid': from_gid, 'to_gid': to_gid}
    elif not from_name or not to_name:
        # Try user_data first (same route from previous search)
        cached = context.user_data.get('resa_route', {})
        if cached.get('from_gid') == from_gid and cached.get('to_gid') == to_gid:
            from_name = from_name or cached.get('from', '')
            to_name = to_name or cached.get('to', '')
        # Fallback: extract from journey legs
        if not from_name or not to_name:
            try:
                legs = journeys[0].get('tripLegs', [])
                if legs:
                    if not from_name:
                        orig = legs[0].get('origin', {})
                        from_name = orig.get('stopPoint', {}).get('name', '') or orig.get('name', '')
                    if not to_name:
                        dest = legs[-1].get('destination', {})
                        to_name = dest.get('stopPoint', {}).get('name', '') or dest.get('name', '')
            except:
                pass

    route_header = ""
    if from_name and to_name:
        route_header = f"🚆 *{escape_md(from_name)} → {escape_md(to_name)}*\n\n"

    if view == 'table':
        response_text = format_journeys_table(journeys, route_header)
    else:
        lines = [route_header + "📋 *Reseförslag*\n" if not route_header else route_header]
        for i, j in enumerate(journeys[:3]):
            lines.append(format_journey(j))
            if i < 2:
                lines.append("────────────")
        response_text = "\n".join(lines)

    last_arr_time = None
    for j in journeys[:3]:
        try:
            legs = j.get('tripLegs', [])
            if legs:
                last_arr_time = legs[-1].get('destination', {}).get('plannedTime', '')
        except:
            pass

    # Compact time as unix timestamp to stay under 64-byte callback_data limit
    later_ts = ''
    if last_arr_time:
        try:
            later_ts = str(int(date_parser.parse(last_arr_time).timestamp()))
        except:
            pass
    later_data = f"resa:later:{from_gid}:{to_gid}:{later_ts}:{view}"

    if view == 'table':
        toggle_btn = InlineKeyboardButton("📋 Listvy", callback_data=f"resa:toggle:{from_gid}:{to_gid}:list")
    else:
        toggle_btn = InlineKeyboardButton("📊 Tabellvy", callback_data=f"resa:toggle:{from_gid}:{to_gid}:table")

    keyboard = [
        [InlineKeyboardButton("🔄 Uppdatera", callback_data=f"resa:refresh:{from_gid}:{to_gid}:{view}"),
         InlineKeyboardButton("⏰ Senare", callback_data=later_data)],
        [toggle_btn],
        [InlineKeyboardButton("🌐 Reseplaneraren", url=f"{MINI_APP_URL}#/journey")]
    ]

    try:
        await _edit_or_reply(update, context, response_text, is_callback=is_callback, msg=msg, reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as e:
        logger.error(f"Failed to format journey response: {e}")
        try:
            await _edit_or_reply(update, context, "❌ Kunde inte visa resor\\.", is_callback=is_callback, msg=msg)
        except Exception:
            pass

# =============================================================================
# REST API for Mini App
# =============================================================================

async def api_stops(request):
    """GET /api/stops?q=xxx&limit=10 - Search stops."""
    q = request.query.get('q', '')
    limit = int(request.query.get('limit', '10'))
    
    if len(q) < 2:
        return web.json_response({'error': 'Query must be at least 2 characters'}, status=400)
    
    stops = await search_stops(q)
    results = []
    for stop in stops[:limit]:
        results.append({
            'gid': stop.get('gid', ''),
            'name': stop.get('name', ''),
            'municipality': stop.get('municipality', {}).get('name', '') if isinstance(stop.get('municipality'), dict) else stop.get('municipality', ''),
            'lat': stop.get('latitude'),
            'lon': stop.get('longitude')
        })
    
    return web.json_response({'results': results})


async def api_departures(request):
    """GET /api/departures/{gid}?limit=10 - Get departures for a stop."""
    gid = request.match_info['gid']
    limit = int(request.query.get('limit', '10'))
    
    departures = await get_departures(gid, limit)
    
    if not departures:
        return web.json_response({'error': 'No departures found'}, status=404)
    
    stop_name = get_stop_name_from_departures(departures)
    
    results = []
    for dep in departures:
        service = dep.get('serviceJourney', {})
        line = service.get('line', {})
        
        planned = dep.get('plannedTime', '')
        estimated = dep.get('estimatedTime', '')
        time_str = estimated or planned
        
        minutes_left = None
        time_display = ''
        if time_str:
            try:
                dt = datetime.fromisoformat(time_str.replace('Z', '+00:00'))
                now = datetime.now(dt.tzinfo)
                minutes_left = int((dt - now).total_seconds() / 60)
                if minutes_left <= 0:
                    time_display = 'Nu'
                elif minutes_left < 60:
                    time_display = f'{minutes_left} min'
                else:
                    time_display = dt.strftime('%H:%M')
            except:
                time_display = time_str[:5] if len(time_str) >= 5 else time_str
        
        # Parse planned/estimated time strings for frontend
        planned_dt_str = ''
        estimated_dt_str = ''
        try:
            if planned:
                planned_dt_str = datetime.fromisoformat(planned.replace('Z', '+00:00')).strftime('%H:%M')
            if estimated:
                estimated_dt_str = datetime.fromisoformat(estimated.replace('Z', '+00:00')).strftime('%H:%M')
        except:
            pass

        results.append({
            'line': line.get('shortName', line.get('name', '?')),
            'destination': service.get('direction', ''),
            'minutesLeft': minutes_left,
            'time': time_display,
            'realtime': bool(estimated),
            'transportMode': line.get('transportMode', 'bus'),
            'platform': dep.get('stopPoint', {}).get('platform', ''),
            'backgroundColor': line.get('backgroundColor', '#007ac9'),
            'foregroundColor': line.get('foregroundColor', '#ffffff'),
            'plannedTimeStr': planned_dt_str,
            'estimatedTimeStr': estimated_dt_str if estimated_dt_str != planned_dt_str else '',
            'isCancelled': dep.get('isCancelled', False),
            'isPartCancelled': dep.get('isPartCancelled', False),
        })
    
    return web.json_response({
        'stop': {'name': stop_name, 'gid': gid},
        'departures': results
    })


async def api_journeys(request):
    """GET /api/journeys?from=gid&to=gid&time=HH:MM&date=YYYY-MM-DD&dateTimeRelatesTo=departure|arrival - Get journeys."""
    from_gid = request.query.get('from', '')
    to_gid = request.query.get('to', '')
    time_param = request.query.get('time', '')
    date_param = request.query.get('date', '')
    relates_to = request.query.get('dateTimeRelatesTo', '')
    
    if not from_gid or not to_gid:
        return web.json_response({'error': 'Both from and to parameters required'}, status=400)
    
    date_time = None
    tz = ZoneInfo('Europe/Stockholm')
    if date_param and time_param:
        dt = datetime.strptime(f"{date_param}T{time_param}", "%Y-%m-%dT%H:%M")
        date_time = dt.replace(tzinfo=tz).isoformat()
    elif date_param:
        dt = datetime.strptime(date_param, "%Y-%m-%d")
        date_time = dt.replace(tzinfo=tz).isoformat()
    elif time_param:
        now = datetime.now(tz)
        dt = now.replace(hour=int(time_param[:2]), minute=int(time_param[3:5]), second=0, microsecond=0)
        date_time = dt.isoformat()
    
    # Direct API call to handle errors
    token = await get_vt_token()
    if not token:
        return web.json_response({'error': 'Internal API Error'}, status=503)

    params = {
        'originGid': from_gid,
        'destinationGid': to_gid,
        'limit': 3
    }
    if date_time:
        params['dateTime'] = date_time
    if relates_to in ('departure', 'arrival'):
        params['dateTimeRelatesTo'] = relates_to

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{VT_API_BASE}/journeys",
                params=params,
                headers={'Authorization': f'Bearer {token}'}
            ) as resp:
                if resp.status != 200:
                    try:
                        err_data = await resp.json()
                        return web.json_response(err_data, status=resp.status)
                    except:
                        return web.json_response({'error': 'Upstream API error'}, status=resp.status)
                
                data = await resp.json()
                journeys = data.get('results', [])
    except Exception as e:
        logger.error(f"Journey API exception: {e}")
        return web.json_response({'error': str(e)}, status=500)
    
    if not journeys:
        # 200 OK but empty results -> valid response
        return web.json_response({'journeys': []})
    
    results = []
    for journey in journeys:
        legs = journey.get('tripLegs', [])
        if not legs:
            continue
        
        first_leg = legs[0]
        last_leg = legs[-1]
        
        try:
            dep_time = date_parser.parse(first_leg.get('origin', {}).get('plannedTime', ''))
            arr_time = date_parser.parse(last_leg.get('destination', {}).get('plannedTime', ''))
            duration = arr_time - dep_time
            duration_min = int(duration.total_seconds() / 60)
            departure_str = dep_time.strftime('%H:%M')
            arrival_str = arr_time.strftime('%H:%M')
        except:
            duration_min = 0
            departure_str = '?'
            arrival_str = '?'
        
        transport_legs = [l for l in legs if l.get('serviceJourney')]
        changes = max(0, len(transport_legs) - 1)
        
        results.append({
            'departure': departure_str,
            'arrival': arrival_str,
            'duration': f'{duration_min} min' if duration_min < 60 else f'{duration_min // 60}h {duration_min % 60}min',
            'durationMinutes': duration_min,
            'changes': changes,
            # Simplified legs for now to match interface
            'legs': [] 
        })
        
        # Populate legs detaljerat
        leg_results = []
        for leg in legs:
            origin = leg.get('origin', {})
            dest = leg.get('destination', {})
            service = leg.get('serviceJourney', {})
            
            try:
                leg_dep = date_parser.parse(origin.get('plannedTime', '')).strftime('%H:%M')
                leg_arr = date_parser.parse(dest.get('plannedTime', '')).strftime('%H:%M')
            except:
                leg_dep = '?'
                leg_arr = '?'
            
            leg_data = {
                'from': origin.get('stopPoint', {}).get('name', origin.get('name', '?')),
                'to': dest.get('stopPoint', {}).get('name', dest.get('name', '?')),
                'departure': leg_dep,
                'arrival': leg_arr
            }
            
            if service:
                line = service.get('line', {})
                leg_data['type'] = 'transport'
                leg_data['mode'] = line.get('transportMode', 'bus')
                leg_data['line'] = line.get('shortName', line.get('name', '?'))
                leg_data['direction'] = service.get('direction', '')
                leg_data['colors'] = {
                    'bg': line.get('backgroundColor', '#007ac9'),
                    'fg': line.get('foregroundColor', '#ffffff')
                }
            else:
                leg_data['type'] = 'walk'
                leg_data['mode'] = 'walk'
            
            leg_results.append(leg_data)
        
        results[-1]['legs'] = leg_results
    
    return web.json_response({'journeys': results})


async def api_health(request):
    """GET /api/health - Health check."""
    return web.json_response({'status': 'ok', 'service': 'vtt-bot'})


def create_api_app():
    """Create the aiohttp web application with CORS."""
    app = web.Application()
    
    # Setup CORS
    cors = aiohttp_cors.setup(app, defaults={
        "*": aiohttp_cors.ResourceOptions(
            allow_credentials=True,
            expose_headers="*",
            allow_headers="*",
            allow_methods=["GET", "OPTIONS"]
        )
    })
    
    # Add API routes
    cors.add(app.router.add_get('/api/health', api_health))
    cors.add(app.router.add_get('/api/stops', api_stops))
    cors.add(app.router.add_get('/api/departures/{gid}', api_departures))
    cors.add(app.router.add_get('/api/journeys', api_journeys))
    
    # Serve static files from webapp/
    webapp_path = '/app/webapp'  # Docker container path
    if not os.path.exists(webapp_path):
        webapp_path = os.path.join(os.path.dirname(__file__), 'webapp')
    if os.path.exists(webapp_path):
        logger.info(f"Serving static files from: {webapp_path}")
        app.router.add_static('/css/', os.path.join(webapp_path, 'css'))
        # NOTE: More specific routes must come FIRST in aiohttp
        app.router.add_static('/js/views/', os.path.join(webapp_path, 'js', 'views'))
        app.router.add_static('/js/', os.path.join(webapp_path, 'js'))
        app.router.add_static('/images/', os.path.join(webapp_path, 'images'))
        app.router.add_static('/icons/', os.path.join(webapp_path, 'icons'))
        
        # Serve index.html for root
        async def index_handler(request):
            return web.FileResponse(os.path.join(webapp_path, 'index.html'))
        app.router.add_get('/', index_handler)
    
    return app


def main():
    """Start the bot."""
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN not set!")
        return

    if not VT_CLIENT_ID or not VT_CLIENT_SECRET:
        logger.error("Västtrafik API credentials not set!")
        return

    # Create application
    app = Application.builder().token(BOT_TOKEN).build()

    # Add handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("donate", donate_command))
    app.add_handler(CommandHandler("crypto", crypto_command))
    app.add_handler(CommandHandler("avgang", departure_command))
    app.add_handler(CommandHandler("a", departure_command))  # Short alias
    app.add_handler(CallbackQueryHandler(help_callback, pattern="^help$"))
    app.add_handler(CallbackQueryHandler(departure_callback, pattern="^dep:"))
    app.add_handler(CommandHandler("resa", resa_command))
    app.add_handler(CommandHandler("r", resa_command))  # Short alias
    app.add_handler(CallbackQueryHandler(resa_callback, pattern="^resa:"))
    app.add_handler(InlineQueryHandler(inline_query))
    app.add_handler(ChosenInlineResultHandler(chosen_inline_result))
    app.add_error_handler(error_handler)

    # Start bot and API server together
    logger.info(f"Starting bot and API server on port {API_PORT}...")
    
    async def run_both():
        # Start API server
        api_app = create_api_app()
        runner = web.AppRunner(api_app)
        await runner.setup()
        site = web.TCPSite(runner, '0.0.0.0', API_PORT)
        await site.start()
        logger.info(f"API server running on http://0.0.0.0:{API_PORT}")
        
        # Start bot (this blocks)
        await app.initialize()
        await app.start()
        await app.updater.start_polling(allowed_updates=[
            "message", "callback_query", "inline_query", "chosen_inline_result"
        ])
        
        # Keep running
        try:
            while True:
                await asyncio.sleep(3600)
        except asyncio.CancelledError:
            pass
        finally:
            await app.updater.stop()
            await app.stop()
            await app.shutdown()
            await runner.cleanup()
    
    asyncio.run(run_both())


if __name__ == '__main__':
    main()
