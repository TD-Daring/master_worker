# -*- coding: utf-8 -*-
"""
⚡ SPYRO — Telegram Bot Guest Account Generator PRO (OB56) ⚡
Developer : 🜲 𝗦𝗣𝗬𝗥𝗢 !!
Platform  : Termux / Android / ShardCloud / Bot Hosting
"""

# ==================== TELEGRAM, MASTER & CYCLE CONFIG ====================
import os

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE").strip()
BOT_NAME = os.environ.get("BOT_NAME", "bot-1").strip()
MASTER_REPORT_URL = os.environ.get("MASTER_REPORT_URL", "https://masterbot-xc45.onrender.com/report").strip()
MASTER_API_SECRET = os.environ.get("MASTER_API_SECRET", "").strip()

# Auto-cycle settings: 10 min work -> 10 min rest (repeat)
WORK_DURATION_SEC = int(os.environ.get("WORK_DURATION_SEC", str(10 * 60)))
REST_DURATION_SEC = int(os.environ.get("REST_DURATION_SEC", str(10 * 60)))
HEARTBEAT_INTERVAL_SEC = 15
DEFAULT_REGION = os.environ.get("DEFAULT_REGION", "IND").strip().upper()
DEFAULT_PREFIX = os.environ.get("DEFAULT_PREFIX", "SPYRO").strip()
DEFAULT_ACTIVE_MODE = str(os.environ.get("DEFAULT_ACTIVE_MODE", "1")).strip().lower() not in ("0", "false", "no", "off")
# =========================================================================

import sys
import re
import json
import html
import time
import uuid
import hmac
import socket
import base64
import random
import string
import hashlib
import ipaddress
import threading
import traceback
from datetime import datetime
from typing import Dict, Optional, List, Any, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import urllib3
import telebot
from telebot import types
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
try:
    import urllib3.util.connection as _u3_conn
    _u3_conn.allowed_gai_family = lambda: socket.AF_INET
except Exception:
    pass

# ==================== PATHS ====================
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SPYRO_ROOT = os.path.join(CURRENT_DIR, "SPYRO-GEN")
ACCOUNTS_DIR = os.path.join(SPYRO_ROOT, "accounts")
EQUIPPED_DIR = os.path.join(SPYRO_ROOT, "equipped")
DEVICES_FILE = os.path.join(SPYRO_ROOT, "devices.json")
ACCOUNT_TXT_FILE = os.path.join(SPYRO_ROOT, "account.txt")
STATE_FILE = os.path.join(SPYRO_ROOT, "job_state.json")

for _d in (SPYRO_ROOT, ACCOUNTS_DIR, EQUIPPED_DIR):
    os.makedirs(_d, exist_ok=True)

_FILE_LOCK = threading.Lock()
REQ_TIMEOUT = (6, 12)

# Global master control state
_MASTER_STATE = {
    "action": "start",      # Controlled by MasterBot ("start" / "stop")
    "phase": "working",     # "working" or "resting"
    "phase_ends_at": 0.0,
}
_MASTER_LOCK = threading.Lock()


def _report_to_master(event: str, acc: dict = None, error: str = "", phase: str = None, phase_left: int = 0) -> str:
    """Sends generated account or heartbeat to MasterBot and returns 'start' or 'stop'."""
    if not MASTER_REPORT_URL or not MASTER_API_SECRET:
        return "start"
    with _MASTER_LOCK:
        cur_phase = phase or _MASTER_STATE.get("phase", "idle")
    payload = {
        "secret": MASTER_API_SECRET,
        "bot_name": BOT_NAME,
        "event": event,
        "phase": cur_phase,
        "phase_left": int(max(0, phase_left)),
        "error": error[:120] if error else "",
    }
    if acc:
        payload.update({
            "uid": str(acc.get("uid", "")),
            "password": str(acc.get("password", "")),
            "account_id": str(acc.get("account_id", "")),
            "nickname": str(acc.get("nickname", acc.get("name", ""))),
            "region": str(acc.get("region", "")),
            "level": acc.get("level"),
            "status": str(acc.get("status", "ACTIVE")),
            "bio_status": bool(acc.get("bio_status", False)),
            "equip_status": acc.get("equip_status", {}),
        })
    try:
        r = requests.post(MASTER_REPORT_URL, json=payload, timeout=6)
        if r.status_code == 200:
            action = str(r.json().get("action", "start")).lower()
            with _MASTER_LOCK:
                _MASTER_STATE["action"] = action
            return action
    except Exception as e:
        print(f"[MASTER WARN:{BOT_NAME}] {e}", flush=True)
    with _MASTER_LOCK:
        return _MASTER_STATE.get("action", "start")


def _master_allowed_to_run() -> bool:
    with _MASTER_LOCK:
        return _MASTER_STATE.get("action", "start") != "stop"


def _auto_cycle_loop():
    """
    Runs continuously:
      - 10 min WORK phase (generates accounts & sends immediately to MasterBot)
      - 10 min REST phase (sleeps in 15s heartbeat ticks so /stopall responds instantly)
    """
    print(f"[CYCLE:{BOT_NAME}] Auto-cycle started ({WORK_DURATION_SEC//60}m work / {REST_DURATION_SEC//60}m rest).", flush=True)
    while True:
        # ---- Check if MasterBot has set us to STOP ----
        action = _report_to_master("heartbeat", phase="stopped", phase_left=0)
        if action == "stop":
            time.sleep(HEARTBEAT_INTERVAL_SEC)
            continue

        # ---- WORK PHASE (10 min) ----
        work_end = time.time() + WORK_DURATION_SEC
        with _MASTER_LOCK:
            _MASTER_STATE["phase"] = "working"
            _MASTER_STATE["phase_ends_at"] = work_end
        print(f"[CYCLE:{BOT_NAME}] WORK phase started ({WORK_DURATION_SEC//60}m).", flush=True)

        last_hb = 0.0
        while time.time() < work_end:
            if not _master_allowed_to_run():
                break
            now = time.time()
            if now - last_hb >= HEARTBEAT_INTERVAL_SEC:
                last_hb = now
                if _report_to_master("heartbeat", phase="working", phase_left=int(work_end - now)) == "stop":
                    break
            try:
                acc = create_guest_account(
                    region=DEFAULT_REGION,
                    name_prefix=DEFAULT_PREFIX,
                    active_mode=DEFAULT_ACTIVE_MODE,
                    bio_text=Config.BIO_TEXT,
                    log_cb=lambda m: print(f"[{BOT_NAME}] {m}", flush=True),
                )
                save_account_split(acc)
                _report_to_master("account", acc=acc, phase="working", phase_left=int(work_end - time.time()))
                time.sleep(_retry_delay())
            except Exception as e:
                print(f"[CYCLE:{BOT_NAME}] Gen retry: {str(e)[:90]}", flush=True)
                time.sleep(_retry_delay())

        # If stopped by MasterBot during work phase, loop back immediately to stopped state
        if not _master_allowed_to_run():
            continue

        # ---- REST PHASE (10 min, heartbeat every 15s) ----
        rest_end = time.time() + REST_DURATION_SEC
        with _MASTER_LOCK:
            _MASTER_STATE["phase"] = "resting"
            _MASTER_STATE["phase_ends_at"] = rest_end
        print(f"[CYCLE:{BOT_NAME}] REST phase started ({REST_DURATION_SEC//60}m).", flush=True)

        while time.time() < rest_end:
            left = int(rest_end - time.time())
            if _report_to_master("heartbeat", phase="resting", phase_left=left) == "stop":
                break
            time.sleep(min(HEARTBEAT_INTERVAL_SEC, max(1, left)))


# ==================== CONFIG ====================
class Config:
    ACCOUNTS_FILE = os.path.join(SPYRO_ROOT, "accounts.json")
    DEVICES_FILE = DEVICES_FILE
    API_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    APP_ID = 100067
    API_BASE = "https://100067.connect.garena.com"
    API_FALLBACK_BASE = "https://ffmconnect.ppmainecoonghj.com"
    REGISTER_AES_KEY = b'4>!?DMF*4U+:T$.4'
    REGISTER_AES_IV = b'tru1*eN!tIC.b}j~'
    DEFAULT_AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
    DEFAULT_AES_IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])
    APP_VERSION = "2.136.1"
    CLIENT_VERSION = "1.135.3"
    CLIENT_VERSION_CODE = "2019118645"
    RELEASE_VERSION = "OB56"
    GAME_VERSION = "1.135.2"
    UNITY_VERSION = "2018.4.12f1"
    UNITY_UA = f"UnityPlayer/{UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
    EQUIP_UNITY_VERSION = "2022.3.47f1"
    EQUIP_UA = "UnityPlayer/2022.3.47f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
    EQUIP_CBP_URL = "https://clientbp.ppmainecoonghj.com"
    REGION_LANG = {
        "BD": "bn", "IND": "hi", "IN": "hi", "PK": "ur", "SG": "en", "ID": "id",
        "ME": "ar", "MENA": "ar", "CIS": "ru", "RU": "ru", "TH": "th", "EU": "en",
        "EUROPE": "en", "US": "en", "USA": "en", "SAC": "es", "LK": "en",
        "VN": "vi", "BR": "pt", "NA": "en", "TW": "zh",
    }
    BRAND = "SPYRO"
    NICK_PREFIX = "SPYRO"
    BIO_TEXT = "[B][C]INSTA-  @mave[FFFFFF].[FFFFFF]surya"
    BIO_FALLBACKS = ["INSTA- @mave.surya", "SPYRO", "Free Fire"]
    EMOTE_ID = 909000001
    NEWBIE_ROLE_ID = 3
    PROFICIENCY_AVATAR_ID = 102000007
    AVATAR_ID = 902000030
    CHARACTER_ID = 102000037


BRAND_NAME = Config.BRAND
API_KEY = Config.API_KEY
APP_ID = Config.APP_ID
REGISTER_AES_KEY = Config.REGISTER_AES_KEY
REGISTER_AES_IV = Config.REGISTER_AES_IV
DEFAULT_AES_KEY = Config.DEFAULT_AES_KEY
DEFAULT_AES_IV = Config.DEFAULT_AES_IV
APP_VERSION = Config.APP_VERSION
CLIENT_VERSION = Config.CLIENT_VERSION
CLIENT_VERSION_CODE = Config.CLIENT_VERSION_CODE
UNITY_VERSION = Config.UNITY_VERSION
RELEASE_VERSION = Config.RELEASE_VERSION
WORKER_COUNT = 3
MAX_RETRIES = 4

# ==================== CONSTANTS ====================
DEVICES = [
    ("Asus ASUS_AI2501_B", "Android OS 12 / API-31 (SP1A.210812.016.C2)", "Adreno (TM) 640", "OpenGL ES 3.2"),
    ("Redmi Note 12 Pro", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 618", "OpenGL ES 3.2"),
    ("Samsung SM-M135F", "Android OS 13 / API-33 (TP1A.220624.014)", "Mali-G68", "OpenGL ES 3.2"),
    ("Realme RMX3630", "Android OS 12 / API-31 (SP1A.210812.016)", "Adreno (TM) 610", "OpenGL ES 3.2"),
    ("Vivo V2149", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 642L", "OpenGL ES 3.2"),
    ("OnePlus CPH2411", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 730", "OpenGL ES 3.2"),
    ("Poco M4 Pro 5G", "Android OS 12 / API-31 (SP1A.210812.016)", "Mali-G57 MC2", "OpenGL ES 3.2"),
]

MIDX_MODELS = ["SM-S918B", "SM-S908B", "SM-S928B", "SM-S921B", "SM-S911B",
               "OnePlus 11", "OnePlus 10 Pro", "Pixel 7 Pro", "Pixel 7", "iQOO 11"]

FIELD_22 = bytes.fromhex(
    "4747524501010100620200001052aa0d669c6a368f08338060d2ee0690053af8"
    "4a41edcd3558556ec10f24f46c93ac64ca41a16732c46a2cb071246a79b89290"
    "32f9e1b6f4ef331bd53cabf29b09b97349a46e9863c0314e1a0d80819fef8aab"
    "f03876b3d037db354a7ccb5c1bce96411fb3753f6f50e44c69c4ed617fa30efb"
    "8ffc0517ff2f636739be1f304d999cfd6fd48bf69454199794c3dc88f55a4bdb"
    "d66534d5a061359cdfd1fb680cd37918df9fdb3cf7d80067b0a3506c90063cf6"
    "2b2ccec11e23913a2fd7c4ef091331967bb518a5ad1e551146b90821be800883"
    "abadde39d6c80a5d798611466c748f075481806c5842ce45e6bd4e3368ec08fe"
    "2ec41ceb880cd86249eb71693f79f0bccf9e590c3fae12519fe08c7a1905d092"
    "7690109e0df28574bb14847225db1a59230e6662ed7730e15ff9a6c815cb41b4"
    "20edeada735a4b03e181037c37c2c850257311df2f07b0a56e759372cbd0268e"
    "3f13a292ee4373e38ab5096e0342a5e0d7fec6da2bbc265d74baadd2b24ee4f7"
    "4862f82c21d6694bac53f8ce80312a30068a6276a641c19b11d0305c6fe2f531"
    "ac7de578b29f543697f5c73663e6f23aa15277b6122dcd4d4171e38f9ac0b173"
    "f39c58416a16c5c1f4a35acd065ce78f449cf538a249339e763272d458e4ed86"
    "c976591a9c066b3a37111e44091eb6b5a795249f3e5145db022a6055f2cc6759"
    "36391312f688f89627845df222a91156555225be36f9714a0ba50246d0f003bd"
    "a3c9c1292ab73b4f79635ddd023218eda93a302d79e023404c14396544a930b9"
    "8ed54771aca7fec10d095587685b473e81a9619764fad9256529dcd6e911f4f4"
    "629612287d4ee3ec5389f6ec4ec020b0e2aac017232a9197be9e46239ce690fe"
    "5d4872b2e98e651510c971667f3aca8b59f3e9d50e43"
)

FIELD_108 = bytes.fromhex(
    "474752450101010082020000243aa1bf13554be33f0200f6d1767341689308bc"
    "b2ea6977a24ad323be3aad7b0f970045730779eb3f10f98ec4545e7fc20809af"
    "d8b9ac72e102d368fd113c6fdf63de2e115e752baf5f9de63ba60fcfad85e322"
    "d3b8f43f0acf550f20197c806017da72975385ac1b7b60af2a62d17c2cdd4d00"
    "bd79ba4f3ee333332f616c8ac050469ca0da21d28f747dfc1f4341d4cde7dc5a"
    "5b68077ae3193ce4b5af27f051136e7e89730aba2eee8815a8543347bbbb1cd2"
    "bec50fea4f3854a446515374517da113d03a6d5ba41fa40e92a210818dc16330"
    "162541af3cfbb64f959294ddfaffb6a2786008888443b5b62de9a66f935dfcb8"
    "131549899b44ba189660b994e37b05e11f1e6c8a87382334c77c5e6dc12dded7"
    "bdedb9162a20c67b8a68cd796eee4b1d4ccba7afbfb4f333dbd8c2e1244026b9"
    "3dceeb1e105c3ab5b8fc8a81b621a2fa4bb5c6ce3419f5f4a774a5d36d6e4f5a"
    "b1696320b06f00d15df1708f97c45d74fa320492ef57f3efecdc9a2c55e72f42"
    "3db2d801f0c2601f1d4840bd25154d8343af2213fdef18a0e8d8b3465e25a9c7"
    "d53fe048ba8df26ce698a67ae0417f44dd5f0a4800b191e335189b63a9a2e861"
    "bb2906a8965f7c600d2cd30fdc7f3ff76ca3a665236af3d8468e7e97abff75e7"
    "fa5c777e06f94fb7dec27e5895dbb1482c5edac0d152dc2980ca67861198eb4f"
    "c98192a460a4e84f36301bcda484ba20c7732a525581407670ca265c5515971f"
    "44a50b58f0ea226e0a6c787c471d8159933b973781354425723baba8ac941f92"
    "3980b361db944ae691bad32f7cfc0985516e102c9d6f8beab6952eda6109c423"
    "1439f2962a1698b9d5340b25d7c54eeeb3181f29727d5eea11d841344d22accc"
    "0c1fee17e91899dce883bcf1dde6860d8b8954925bd592014865185ac7fd86b4"
    "04189baaea684a857d98ed4b3ea0c2a7f8cdf3d86825"
)

KEYSTREAM = bytes([
    0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30,
    0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37,
    0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31,
    0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30,
])

COOKIE_POOL = [
    "datadome=y23Z3X17pgkMHEt5zY8dqxC6BIf7WJMgC0RXNbqifHT7t9zajKe_hegFb1Ie9_7JixXpz7FRGVodOn~mWPk_NrqIIhUOXDYqKOahzoRQcyEy77GWEMcdA9_MqPJeM5qv",
    "datadome=oYpIhVco_RFvLHe_T9KFd5wuY0gcQuNfrlt4rHJY5QOkwv4TGt8gPMK32MbHuBdzJyfXnXlfzNZT_2tHr2kys8AMYT2~T71QP1S78_7Pdx4JLOXdSrflPT6cOX2vsyJh",
    "datadome=xJ8LmPnQvRtYbKc2dWfGhS4eZa9iUjM3oXpN6qT1vR7yL5kC8mB0nD4fH2gE6aJ",
]

# ==================== REGION ROUTING ====================
REGION_URLS = {
    "IND": {"server": "https://loginbp.ppmainecoonghj.com/", "fallback_server": "https://loginbp.ppmainecoonghj.com/",
            "client": "https://clientbp.freefireind.in/", "fallback_client": "https://clientbp.freefireind.in/"},
    "AMERICA": {"server": "https://loginbp.ppmainecoonghj.com/", "fallback_server": "https://loginbp.ppmainecoonghj.com/",
                "client": "https://client.us.freefiremobile.com/", "fallback_client": "https://client.us.freefiremobile.com/"},
    "OTHERS": {"server": "https://loginbp.ppmainecoonghj.com/", "fallback_server": "https://loginbp.ppmainecoonghj.com/",
               "client": "https://clientbp.ppmainecoonghj.com/", "fallback_client": "https://clientbp.ppmainecoonghj.com/"},
}
AMERICA_REGIONS = {"AMERICA", "US", "USA", "NA", "BR", "SAC", "CA", "MX", "LATAM"}
LOGIN_REGION_OVERRIDES = {"BR": "SAC"}
_CHOOSE_ALIASES = {"USA": "US", "NA": "US", "EUROPE": "EU", "CIS": "RU"}
ALL_SERVERS = ["IND", "BR", "USA", "ID", "TH", "VN", "ME", "SG", "PK", "BD", "EUROPE", "RU", "NA", "SAC", "TW"]
SPOOF_IP_HEADERS = str(os.environ.get("SPOOF_IP_HEADERS", "1")).strip().lower() not in ("0", "false", "no", "off")

REGION_IP_CIDRS = {
    "IND": ["27.56.0.0/13", "49.32.0.0/11", "106.51.0.0/16", "117.192.0.0/12", "182.64.0.0/11"],
    "BD": ["27.147.128.0/17", "37.111.192.0/19", "114.130.0.0/17", "115.127.0.0/17"],
    "ID": ["36.64.0.0/11", "101.255.0.0/16", "114.120.0.0/13", "180.240.0.0/12"],
    "TH": ["1.46.0.0/15", "27.55.0.0/16", "49.228.0.0/15", "171.96.0.0/13"],
    "VN": ["1.52.0.0/14", "14.160.0.0/11", "27.64.0.0/12", "113.160.0.0/12"],
    "PK": ["39.32.0.0/11", "111.68.96.0/19", "182.176.0.0/12"],
    "ME": ["2.88.0.0/13", "5.100.0.0/14", "37.104.0.0/13", "94.200.0.0/13"],
    "BR": ["177.0.0.0/13", "186.192.0.0/12", "189.0.0.0/11", "200.96.0.0/12"],
    "EUROPE": ["2.16.0.0/12", "5.144.0.0/14", "62.0.0.0/12", "80.0.0.0/11"],
    "RU": ["2.92.0.0/14", "5.136.0.0/13", "31.128.0.0/12"],
    "NA": ["3.0.0.0/9", "8.0.0.0/12", "24.0.0.0/10"],
    "US": ["3.0.0.0/9", "8.0.0.0/12", "24.0.0.0/10"],
    "SAC": ["186.0.0.0/10", "190.0.0.0/11", "200.0.0.0/11"],
    "TW": ["1.160.0.0/12", "36.224.0.0/12", "114.24.0.0/12"],
    "SG": ["116.12.0.0/14", "118.189.0.0/16", "119.56.0.0/16"],
}


def region_group(region):
    reg = str(region or "").upper()
    if reg in ("IND", "IN"): return "IND"
    if reg in AMERICA_REGIONS: return "AMERICA"
    return "OTHERS"


def region_urls(region): return REGION_URLS[region_group(region)]
def region_server(region): return region_urls(region)["server"].rstrip("/")
def region_client(region): return region_urls(region)["client"].rstrip("/")


def region_client_ip(region):
    reg = str(region or "IND").upper()
    cidrs = REGION_IP_CIDRS.get(reg) or REGION_IP_CIDRS["IND"]
    try:
        net = ipaddress.ip_network(random.choice(cidrs), strict=False)
        total = 2 ** (32 - net.prefixlen)
        if total <= 2: return str(net.network_address)
        return str(net.network_address + random.randint(1, total - 2))
    except Exception:
        return "27.59.76.116"


def apply_ip_headers(headers, client_ip):
    if not client_ip or not SPOOF_IP_HEADERS: return headers
    headers["X-Forwarded-For"] = client_ip
    headers["X-Real-IP"] = client_ip
    headers["Client-IP"] = client_ip
    return headers


# ==================== SIMPLE 2-3 SEC DELAY ====================
_WORKING_LOGIN_PROFILE = {}
_PROFILE_LOCK = threading.Lock()


def _retry_delay() -> float:
    return round(random.uniform(2.0, 3.0), 2)


# ==================== CRYPTO & PROTOBUF ====================
def sign(payload): return hmac.new(API_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()


def aes_encrypt(plain, key=None, iv=None):
    return AES.new(key or REGISTER_AES_KEY, AES.MODE_CBC, iv or REGISTER_AES_IV).encrypt(pad(plain, AES.block_size))


def encode_varint(n):
    if n < 0: n &= (1 << 64) - 1
    res = bytearray()
    while True:
        b = n & 0x7F; n >>= 7
        if n: res.append(b | 0x80)
        else: res.append(b); break
    return bytes(res)


def create_proto(fields):
    buf = bytearray()
    for fn in sorted(int(k) for k in fields.keys()):
        value = fields[fn] if fn in fields else fields.get(str(fn))
        if value is None: continue
        if isinstance(value, dict) and not value: continue
        if isinstance(value, bool):
            buf.extend(encode_varint((fn << 3) | 0)); buf.extend(encode_varint(int(value)))
        elif isinstance(value, int):
            buf.extend(encode_varint((fn << 3) | 0)); buf.extend(encode_varint(value))
        elif isinstance(value, str):
            enc = value.encode("utf-8")
            buf.extend(encode_varint((fn << 3) | 2)); buf.extend(encode_varint(len(enc))); buf.extend(enc)
        elif isinstance(value, (bytes, bytearray)):
            buf.extend(encode_varint((fn << 3) | 2)); buf.extend(encode_varint(len(value))); buf.extend(value)
        elif isinstance(value, dict):
            sub = create_proto(value)
            buf.extend(encode_varint((fn << 3) | 2)); buf.extend(encode_varint(len(sub))); buf.extend(sub)
    return bytes(buf)


def _xor_open_id(open_id):
    b = open_id.encode("utf-8")
    return bytes(x ^ KEYSTREAM[i % len(KEYSTREAM)] for i, x in enumerate(b))


field14 = _xor_open_id


def _read_varint(data, pos):
    result = 0; shift = 0
    while pos < len(data):
        bv = data[pos]; pos += 1
        result |= (bv & 0x7F) << shift
        if not (bv & 0x80): break
        shift += 7
    return result, pos


def _parse_proto_try(raw):
    if not raw: return None
    out = {}; pos = 0; seen = 0
    try:
        while pos < len(raw):
            tag, pos = _read_varint(raw, pos)
            if tag == 0: return None
            fn, wt = tag >> 3, tag & 7
            if fn == 0 or fn > 536870911: return None
            if wt == 0:
                v, pos = _read_varint(raw, pos); out[fn] = v
            elif wt == 2:
                ln, pos = _read_varint(raw, pos)
                if pos + ln > len(raw): return None
                val = raw[pos:pos + ln]; pos += ln
                nested = _parse_proto_try(val)
                if nested: out[fn] = nested
                else:
                    try: out[fn] = val.decode("utf-8")
                    except Exception: out[fn] = val.hex()
            elif wt == 5:
                if pos + 4 > len(raw): return None
                out[fn] = raw[pos:pos + 4].hex(); pos += 4
            elif wt == 1:
                if pos + 8 > len(raw): return None
                out[fn] = raw[pos:pos + 8].hex(); pos += 8
            else: return None
            seen += 1
        return out if seen else None
    except Exception:
        return None


def _aes_decrypt(d, key=None, iv=None):
    if not d or len(d) % 16 != 0: return d
    try:
        raw = AES.new(key or REGISTER_AES_KEY, AES.MODE_CBC, iv or REGISTER_AES_IV).decrypt(d)
        try: return unpad(raw, AES.block_size)
        except ValueError: return raw
    except Exception: return d


def decode_response_proto(raw):
    if not raw: return None
    for off in (0, 64, 65, 48, 32, 16, 8, 4):
        if off >= len(raw): continue
        cand = _parse_proto_try(raw[off:])
        if cand: return cand
    for k, v in ((REGISTER_AES_KEY, REGISTER_AES_IV), (DEFAULT_AES_KEY, DEFAULT_AES_IV)):
        dec = _aes_decrypt(raw, k, v)
        if dec != raw:
            for off in (0, 64, 48, 32):
                if off >= len(dec): continue
                cand = _parse_proto_try(dec[off:])
                if cand: return cand
    return None


# ==================== 64-CHAR UPPERCASE HEX PASSWORD ====================
def generate_64hex_password():
    return "".join(random.choice("0123456789ABCDEF") for _ in range(64))


def generate_random_name(prefix="SPYRO"):
    clean_pfx = re.sub(r'[^A-Za-z0-9]', '', (prefix or "SPYRO").strip()).upper()[:6] or "SPYRO"
    chars = string.ascii_uppercase + string.digits
    return f"{clean_pfx}_{''.join(random.choices(chars, k=5))}"[:12]


def _lang_for(region): return Config.REGION_LANG.get(str(region or "BD").upper(), "en")


def ua(region="BD"):
    reg = str(region or "BD").upper(); lang = _lang_for(reg)
    model = random.choice(MIDX_MODELS)
    ver = random.choice(["11", "12", "13", "14"])
    return f"GarenaMSDK/4.0.44({model} ;Android {ver};{lang};{reg};app {APP_VERSION} {CLIENT_VERSION_CODE};)"


def _make_session():
    s = requests.Session(); s.verify = False; return s


def _clean_base_url(url):
    base = str(url or "").strip().rstrip("/")
    for suffix in ("/MajorLogin", "/GetLoginData", "/ChooseNewbieChoice", "/MajorRegister", "/ChooseRegion"):
        if base.endswith(suffix): base = base[:-len(suffix)]; break
    if base and "://" not in base: base = f"https://{base}"
    return base


def _save_device_entry(uid_key, device_id, client_ip, dev_tuple=None):
    model, sys_sw, gpu_r, gpu_v = dev_tuple or random.choice(DEVICES)
    brand = model.split()[0] if model else "Xiaomi"
    with _FILE_LOCK:
        try:
            devs = {}
            if os.path.exists(DEVICES_FILE):
                with open(DEVICES_FILE, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict): devs = d
            devs[str(uid_key)] = {"unique_device_id": device_id, "client_ip": client_ip,
                                  "brand": brand, "model": model, "gpu_renderer": gpu_r,
                                  "gpu_version": gpu_v, "system_software": sys_sw}
            tmp = DEVICES_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f: json.dump(devs, f, indent=2)
            os.replace(tmp, DEVICES_FILE)
        except Exception: pass


# ==================== SAVE LOGIC ====================
def _region_file(base_dir, region, prefix="Accounts"):
    return os.path.join(base_dir, f"{prefix}-{str(region or 'BD').upper()}.json")


def save_account_split(data):
    region = str(data.get("region") or "BD").upper()
    acc_path = _region_file(ACCOUNTS_DIR, region, "Accounts")
    eqp_path = _region_file(EQUIPPED_DIR, region, "Equipped")
    uid = str(data.get("uid"))
    password = str(data.get("password"))

    acc_record = {
        "uid": uid,
        "password": password,
        "account_id": str(data.get("account_id")),
        "nickname": data.get("nickname") or data.get("name"),
        "region": region,
        "created_at": data.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    eqp_record = dict(data); eqp_record["region"] = region

    with _FILE_LOCK:
        for path, rec, key in ((acc_path, acc_record, "uid"), (eqp_path, eqp_record, "uid")):
            existing = []
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        c = json.load(f)
                        if isinstance(c, list): existing = c
                except Exception: existing = []
            replaced = False
            for i, e in enumerate(existing):
                if str(e.get(key)) == str(rec.get(key)):
                    existing[i] = rec; replaced = True; break
            if not replaced: existing.append(rec)
            try:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(existing, f, indent=2, ensure_ascii=False)
                os.replace(tmp, path)
            except Exception: pass

        try:
            with open(ACCOUNT_TXT_FILE, "a", encoding="utf-8") as f:
                f.write(f"{uid}:{password}\n")
        except Exception:
            pass


# ==================== OB56 MAJORLOGIN PROFILES ====================
def _build_login_fields_for_profile(profile, open_id, auth_token, lang, region, client_ip, device_id, login_data=False):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    reg = str(region or "BD").upper()

    if profile == "max_profile":
        fields = {
            3: now, 4: "free fire", 5: 1, 7: "2.133.21",
            8: "Android OS 10 / API-29 (QP1A.190711.020/1617006012)",
            9: "Handheld", 10: "Vi India", 11: "WIFI", 12: 1600, 13: 720, 14: "320",
            15: "ARM64 FP ASIMD AES | 2301 | 8", 16: 2799,
            17: "PowerVR Rogue GE8320", 18: "OpenGL ES 3.2 build 1.11@5425693",
            19: f"Google|{uuid.uuid4()}", 20: client_ip or "27.59.76.116",
            21: lang or "en", 22: str(open_id), 23: "4", 24: "Handheld",
            25: "realme RMX2189", 26: reg, 29: str(auth_token), 30: 1,
            41: "Vi India", 42: "WIFI", 57: "1ac4b80ecf0478a44203bf8fac6120f5",
            60: 19799, 61: 398, 62: 5056, 64: 630, 65: 19999, 66: 398, 67: 19799, 73: 1,
            74: "/data/app/com.dts.freefiremax-wM_nCGkPxQvCg13Ysj9JlQ==/lib/arm64", 76: 2,
            77: "38f4751a330688ab124c2c804cec90a5|/data/app/com.dts.freefiremax-wM_nCGkPxQvCg13Ysj9JlQ==/base.apk",
            78: 2, 79: 2, 81: "64", 83: "2019118527", 85: 3, 86: "OpenGLES3", 87: 3071,
            88: 4, 92: 26920, 93: "android_max",
            94: "KqsHT6NSaJMIoBpF19ueWylT2LLilQWlyDB5nQyQ2jsLu3lEd8JXKTxMx65YpoRiQkxpKiSBnUtmwpxCc5vDg6wfBGbnRWlykj7m2+kr9/ErkBD9",
            95: 111207, 96: '{"cur_rate":null,"support_etc2":true}', 97: 1,
            99: "0" if login_data else "4", 100: "4", 104: 13135, 105: 1,
            106: "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|b6756df94c9ff39b46f783f0998378a7",
            107: "1.ba9dc3de1bf701c3",
        }
        if login_data: fields[90] = "New Delhi"; fields[91] = "DL"
        return aes_encrypt(create_proto(fields), REGISTER_AES_KEY, REGISTER_AES_IV)

    if profile == "v3_th":
        fields = {
            3: now, 4: "free fire", 5: 1, 7: "1.132.21",
            8: "Android OS 10 / API-29 (QKQ1.190910.002/V12.5.3.0.QFGMIXM)",
            9: "Handheld", 10: "Banglalink", 11: "WIFI", 12: 1625, 13: 750, 14: "480",
            15: "ARM64 FP ASIMD AES | 2208 | 8", 16: 3736,
            17: "Adreno (TM) 512",
            18: "OpenGL ES 3.2 V@415.0 (GIT@389f9e1, I4b4012dc33, 1605186217) (Date:11/12/20)",
            19: device_id, 20: client_ip or "103.123.168.247", 21: "en", 22: str(open_id),
            23: "4", 24: "Handheld", 25: "Xiaomi Redmi Note 7", 26: reg, 29: str(auth_token),
            30: 1, 41: "Banglalink", 42: "WIFI", 57: "7428b253defc164018c604a1ebbfebdf",
            60: 51013, 61: 5607, 62: 3471, 63: 10, 64: 5751, 65: 51013, 66: 5751, 67: 51013, 73: 2,
            74: "/data/app/com.dts.freefireth-nEgDZj5QvYYPnCotpnFl8A==/lib/arm64", 76: 1,
            77: "2005116b63d621a3d42d55a46afff998|/data/app/com.dts.freefireth-nEgDZj5QvYYPnCotpnFl8A==/base.apk",
            78: 3, 79: 2, 81: "64", 83: "2019121489", 86: "OpenGLES2", 87: 3071, 88: 4, 92: 8643,
            93: "android",
            94: "KqsHT0ON/tZL2/nZlhh0IpPba+i/fp/yRzmQMPDHXf3mvkLFBQrsme6WHtOLXga9MRCt7wXdiOEuyfWvj0kHjjpmth0=",
            95: 1111107, 96: '{"cur_rate":null,"support_etc2":false}', 97: 1, 98: 1,
            99: "0" if login_data else "4", 100: "4", 102: bytes.fromhex("165d4d15560a0f0537"),
            104: 2910, 105: 1,
            106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|6a424c8e961f5b2ca2bb70259b5a2685",
            107: "1.d730388340c30660", 108: FIELD_108,
        }
        if login_data: fields[90] = "Oran"; fields[91] = "31"; fields[103] = 1
        return aes_encrypt(create_proto(fields), REGISTER_AES_KEY, REGISTER_AES_IV)

    if profile == "v2_th":
        fields = {
            3: now, 4: "free fire", 5: 1, 7: "1.135.2",
            8: "Android OS 9 / API-28 (PQ3A.190605.07291804/3793265)",
            9: "Handheld", 10: "Grameenphone", 11: "WIFI", 12: 1334, 13: 750, 14: "240",
            15: "x86-64 SSE3 SSE4.1 SSE4.2 AVX | 2865 | 6", 16: 3003,
            17: "Adreno (TM) 750", 18: "OpenGL ES 3.1 v1", 19: f"Google|{uuid.uuid4()}",
            20: client_ip or "127.0.0.1", 21: "en", 22: str(open_id), 23: "4", 24: "Handheld",
            25: "Honor PGT-AN10", 26: reg, 29: str(auth_token), 30: 1, 41: "Grameenphone",
            42: "WIFI", 57: "7428b253defc164018c604a1ebbfebdf", 60: 52692, 61: 47931, 62: 2519,
            63: 726, 64: 24262, 65: 28234, 66: 50255, 67: 52692, 73: 2,
            74: "/data/app/com.dts.freefireth-VPWGe-4P0G_LGL5yj69Irw==/lib/arm64", 76: 1,
            77: "2005116b63d621a3d42d55a46afff998|/data/app/com.dts.freefireth-VPWGe-4P0G_LGL5yj69Irw==/base.apk",
            78: 3, 79: 2, 81: "64", 83: "2019121489", 85: 3, 86: "OpenGLES2", 87: 4095, 88: 4,
            92: 14785, 93: "android",
            94: "KqsHTxvCCrOkHI486SLJ8ykx7WNQBWhjELz2pcN2nc5mjG3DjK/bqKDt/GtxSvHwh9k2rre5VTnCP7gQoNJI3xwWxy4=",
            95: 1111107, 96: '{"cur_rate":[60,45,30],"support_etc2":false}', 97: 1, 98: 1,
            99: "0" if login_data else "4", 100: "4",
            102: b"D\x01B\x15\x02ZYT\x19P^A_UC_\x11<\n\x03[\\\f)]_\"X\x04Ya\b\x046",
            104: 9164, 105: 1,
            106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|6a424c8e961f5b2ca2bb70259b5a2685",
            107: "1.ca0297f5195a4bdf", 108: FIELD_108,
        }
        if login_data: fields[90] = "Oran"; fields[91] = "31"; fields[103] = 1
        return aes_encrypt(create_proto(fields), REGISTER_AES_KEY, REGISTER_AES_IV)
    return None


# ==================== REGISTRATION & LOGIN ====================
REG_HEADERS = {"Connection": "Keep-Alive", "Accept": "application/json", "Accept-Encoding": "gzip",
               "Content-Type": "application/json; charset=utf-8", "Host": "100067.connect.garena.com"}
MAJOR_HEADERS = {"User-Agent": Config.UNITY_UA, "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
                 "X-GA-SV": "1789535859", "Authorization": "Bearer ", "X-GA": "v1 1",
                 "ReleaseVersion": RELEASE_VERSION, "Content-Type": "application/x-www-form-urlencoded",
                 "X-Unity-Version": UNITY_VERSION}


def _oauth_post(session, path, headers, data):
    last_exc = None
    for base in (Config.API_BASE, Config.API_FALLBACK_BASE):
        try:
            h = dict(headers); h["Host"] = base.split("//", 1)[-1].split("/", 1)[0]
            return session.post(f"{base}{path}", headers=h, data=data, timeout=REQ_TIMEOUT, verify=False)
        except Exception as e:
            last_exc = e
            time.sleep(_retry_delay())
    raise last_exc


def _register_global_direct(reg, password, name):
    reg = str(reg or "BD").upper()
    ip_reg = LOGIN_REGION_OVERRIDES.get(reg, reg)
    lang = _lang_for(ip_reg); client_ip = region_client_ip(ip_reg)
    session = _make_session()
    try:
        reg_payload = json.dumps({"app_id": APP_ID, "client_type": 2, "password": password, "source": 2}, separators=(",", ":"))
        h = dict(REG_HEADERS); h["User-Agent"] = ua(ip_reg); h["Cookie"] = random.choice(COOKIE_POOL)
        h["Authorization"] = f"Signature {sign(reg_payload)}"; apply_ip_headers(h, client_ip)
        r = _oauth_post(session, "/api/v2/oauth/guest:register", h, reg_payload)
        if r.status_code == 429:
            raise RuntimeError("rate limited (429)")
        if r.status_code != 200:
            raise RuntimeError(f"guest:register HTTP {r.status_code}")
        j = r.json()
        if j.get("code") != 0:
            raise RuntimeError(f"guest:register api_{j.get('code')}")
        uid = str(j["data"]["uid"])

        hx = "0123456789abcdef"
        device_id = ("02-" + "".join(random.choice(hx) for _ in range(8)) + "-" +
                     "".join(random.choice(hx) for _ in range(4)) + "-" +
                     "".join(random.choice(hx) for _ in range(4)) + "-" +
                     "".join(random.choice(hx) for _ in range(4)) + "-" +
                     "".join(random.choice(hx) for _ in range(12)))
        tok_payload = json.dumps({"client_id": APP_ID, "client_secret": API_KEY, "client_type": 2,
                                  "device_id": device_id, "password": password, "response_type": "token",
                                  "uid": int(uid)}, separators=(",", ":"))
        th = dict(h); th["Authorization"] = f"Signature {sign(tok_payload)}"; th["Cookie"] = random.choice(COOKIE_POOL)
        apply_ip_headers(th, client_ip)
        r = _oauth_post(session, "/api/v2/oauth/guest/token:grant", th, tok_payload)
        if r.status_code != 200: raise RuntimeError(f"token:grant HTTP {r.status_code}")
        j = r.json()
        if j.get("code") != 0: raise RuntimeError(f"token:grant api_{j.get('code')}")
        access_token = j["data"]["access_token"]; open_id = j["data"]["open_id"]

        proto = create_proto({1: name, 2: access_token, 3: open_id, 4: device_id,
                              5: 102000007, 6: 4, 7: 1, 9: "guest", 13: 1,
                              14: field14(open_id), 15: lang, 16: 1, 22: FIELD_22})

        reg_servers = []
        for s_url in (region_server(ip_reg), region_urls(ip_reg).get("fallback_server", "").rstrip("/")):
            if s_url and s_url not in reg_servers: reg_servers.append(s_url)

        r = None; used_mbase = reg_servers[0]; last_reg_err = "MajorRegister failed"
        for mbase in reg_servers:
            mh = dict(MAJOR_HEADERS); mh["Host"] = mbase.split("//", 1)[-1].split("/", 1)[0]
            mh["X-GA-SV"] = str(int(time.time())); mh["Content-Type"] = "application/octet-stream"
            mh["Authorization"] = f"Bearer {access_token}"; apply_ip_headers(mh, client_ip)
            try:
                resp_try = session.post(f"{mbase}/MajorRegister", headers=mh,
                                        data=aes_encrypt(proto, REGISTER_AES_KEY, REGISTER_AES_IV),
                                        timeout=REQ_TIMEOUT, verify=False)
                if resp_try.status_code == 200: r = resp_try; used_mbase = mbase; break
                body_text = (resp_try.text or "")[:180]
                if "dirty" in body_text.lower(): raise RuntimeError("dirty nickname rejected")
                last_reg_err = f"MajorRegister[{mbase}] HTTP {resp_try.status_code}: {body_text}"
            except RuntimeError: raise
            except Exception as e: last_reg_err = f"MajorRegister[{mbase}] exc: {e}"

        if r is None: raise RuntimeError(last_reg_err)

        assigned = None; reg_acc_id = None; resp = r.content or b""
        parsed_r1 = decode_response_proto(resp)
        if isinstance(parsed_r1, dict):
            if parsed_r1.get(3) and str(parsed_r1.get(3)).isdigit(): reg_acc_id = str(parsed_r1[3])
            if isinstance(parsed_r1.get(9), str) and parsed_r1.get(9): assigned = parsed_r1[9]
        if not assigned and resp[:1] == b"\x4a" and len(resp) >= 2:
            n = resp[1]; assigned = resp[2:2 + n].decode("utf-8", "replace")

        if assigned:
            proto2 = create_proto({1: assigned, 2: access_token, 3: open_id, 4: device_id,
                                   5: 102000007, 6: 4, 7: 1, 9: "guest", 13: 1,
                                   14: field14(open_id), 15: lang, 16: 1, 22: FIELD_22})
            mh = dict(MAJOR_HEADERS); mh["Host"] = used_mbase.split("//", 1)[-1].split("/", 1)[0]
            mh["X-GA-SV"] = str(int(time.time())); mh["Content-Type"] = "application/octet-stream"
            mh["Authorization"] = f"Bearer {access_token}"; apply_ip_headers(mh, client_ip)
            r2 = session.post(f"{used_mbase}/MajorRegister", headers=mh,
                              data=aes_encrypt(proto2, REGISTER_AES_KEY, REGISTER_AES_IV),
                              timeout=REQ_TIMEOUT, verify=False)
            if r2.status_code != 200: raise RuntimeError(f"MajorRegister confirm HTTP {r2.status_code}")
            parsed_r2 = decode_response_proto(r2.content or b"")
            if isinstance(parsed_r2, dict) and parsed_r2.get(3) and str(parsed_r2.get(3)).isdigit():
                reg_acc_id = str(parsed_r2[3])

        if reg_acc_id:
            try:
                nc_body = aes_encrypt(create_proto({1: int(reg_acc_id), 2: 1, 3: 3}), REGISTER_AES_KEY, REGISTER_AES_IV)
                nch = dict(MAJOR_HEADERS); nch["Host"] = used_mbase.split("//", 1)[-1].split("/", 1)[0]
                nch["X-GA-SV"] = str(int(time.time())); apply_ip_headers(nch, client_ip)
                session.post(f"{used_mbase}/ChooseNewbieChoice", headers=nch, data=nc_body, timeout=REQ_TIMEOUT, verify=False)
            except Exception: pass

        return uid, device_id, (assigned or name), reg_acc_id, used_mbase, access_token, open_id
    finally:
        try: session.close()
        except Exception: pass


def _parse_majorlogin_body(body):
    if not body or len(body) < 20: raise RuntimeError("MajorLogin empty body")
    token = None; parsed = None
    candidates = [_aes_decrypt(body, REGISTER_AES_KEY, REGISTER_AES_IV),
                  _aes_decrypt(body, DEFAULT_AES_KEY, DEFAULT_AES_IV)]
    if len(body) > 64: candidates.append(body[64:])
    candidates.append(body)
    for off in (48, 32, 16, 8):
        if len(body) > off: candidates.append(body[off:])
    for buf in candidates:
        if not buf: continue
        p = _parse_proto_try(buf)
        if isinstance(p, dict):
            cand = p.get(8)
            if isinstance(cand, str) and cand.startswith("eyJ") and cand.count(".") == 2:
                token = cand; parsed = p; break
    if not token:
        m = re.search(rb"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+", body)
        if not m: raise RuntimeError("MajorLogin: no JWT in response")
        token = m.group(0).decode("utf-8", errors="ignore")
    try:
        pb = token.split(".")[1]; pad_ = "=" * (4 - len(pb) % 4)
        dj = json.loads(base64.urlsafe_b64decode(pb + pad_))
    except Exception: raise RuntimeError("JWT decode failed")
    acc_id = dj.get("account_id") or dj.get("external_id") or dj.get("uid")
    if not acc_id: raise RuntimeError("MajorLogin: no account_id")
    lock = str(dj.get("lock_region") or dj.get("noti_region") or "")
    server_url = ""; server_time = int(time.time())
    if isinstance(parsed, dict):
        u = parsed.get(10)
        if isinstance(u, str) and u: server_url = u
        st = parsed.get(21)
        if st and str(st).isdigit(): server_time = int(st)
    return {"account_id": str(acc_id), "lock_region": lock, "jwt": token,
            "server_url": server_url, "server_time": server_time}


def _post_majorlogin(session, access_token, open_id, lang, reg, client_ip, device_id, preferred_mbase=None):
    login_reg = LOGIN_REGION_OVERRIDES.get(reg, reg)
    login_lang = _lang_for(login_reg) if login_reg != reg else lang
    grp = region_group(reg)
    with _PROFILE_LOCK: cached = _WORKING_LOGIN_PROFILE.get(grp)
    default_order = ["max_profile", "v3_th", "v2_th"] if grp == "IND" else ["v3_th", "v2_th", "max_profile"]
    order = ([cached] + [p for p in default_order if p != cached]) if cached in default_order else default_order
    servers = []
    for s_url in (preferred_mbase, region_server(reg), region_urls(reg).get("fallback_server", "").rstrip("/")):
        if s_url and s_url not in servers: servers.append(s_url)
    last_err = "MajorLogin failed"
    for mbase in servers:
        for prof in order:
            body = _build_login_fields_for_profile(prof, open_id, access_token, login_lang, login_reg,
                                                   client_ip, device_id, login_data=False)
            if not body: continue
            mh = dict(MAJOR_HEADERS); mh["Host"] = mbase.split("//", 1)[-1].split("/", 1)[0]
            mh["X-GA-SV"] = str(int(time.time())); apply_ip_headers(mh, client_ip)
            try:
                r = session.post(f"{mbase}/MajorLogin", headers=mh, data=body, timeout=REQ_TIMEOUT, verify=False)
            except Exception as e:
                last_err = f"MajorLogin[{prof}@{mbase}] exc: {e}"; continue
            if r.status_code == 200:
                info = _parse_majorlogin_body(r.content)
                with _PROFILE_LOCK: _WORKING_LOGIN_PROFILE[grp] = prof
                return info, prof, mbase
            txt = (r.text or "")[:140]
            last_err = f"MajorLogin[{prof}@{mbase}] HTTP {r.status_code}: {txt}"
    raise RuntimeError(last_err)


def _post_choose_region(session, jwt, region, client_ip, mbase=None):
    region = str(region or "ID").upper(); reg = _CHOOSE_ALIASES.get(region, region)
    cbase = (mbase or region_server(region)).rstrip("/")
    body = aes_encrypt(create_proto({1: reg}), REGISTER_AES_KEY, REGISTER_AES_IV)
    h = {"Host": cbase.split("//", 1)[-1].split("/", 1)[0], "User-Agent": Config.UNITY_UA,
         "Connection": "Keep-Alive", "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
         "Content-Type": "application/x-www-form-urlencoded", "Authorization": f"Bearer {jwt}",
         "X-Unity-Version": UNITY_VERSION, "X-GA": "v1 1", "X-GA-SV": str(int(time.time())),
         "ReleaseVersion": RELEASE_VERSION}
    apply_ip_headers(h, client_ip)
    r = session.post(f"{cbase}/ChooseRegion", data=body, headers=h, timeout=REQ_TIMEOUT, verify=False)
    if r.status_code != 200: raise RuntimeError(f"ChooseRegion HTTP {r.status_code}")
    return True


def _majorlogin_lock(access_token, open_id, lang, reg, device_id, preferred_mbase=None, client_ip=None, bind_region=None):
    session = _make_session()
    try:
        login_reg = LOGIN_REGION_OVERRIDES.get(reg, reg)
        client_ip = client_ip or region_client_ip(login_reg)
        info, prof, used_mbase = _post_majorlogin(session, access_token, open_id, lang, reg,
                                                  client_ip, device_id, preferred_mbase=preferred_mbase)
        if bind_region and (not info.get("lock_region") or info.get("lock_region", "").upper() != bind_region.upper()):
            try:
                _post_choose_region(session, info["jwt"], bind_region, client_ip, mbase=used_mbase)
                info, prof, used_mbase = _post_majorlogin(session, access_token, open_id, lang, reg,
                                                          client_ip, device_id, preferred_mbase=used_mbase)
            except Exception: pass
        return info, client_ip, prof
    finally:
        try: session.close()
        except Exception: pass


def _post_getlogindata(jwt, open_id, lang, reg, device_id, profile, client_ip=None, server_url=None):
    login_reg = LOGIN_REGION_OVERRIDES.get(reg, reg)
    login_lang = _lang_for(login_reg) if login_reg != reg else lang
    rurls = region_urls(reg); bases = []
    for cand in (_clean_base_url(rurls.get("client", "")), _clean_base_url(server_url or ""),
                 _clean_base_url(rurls.get("fallback_client", ""))):
        if cand and cand not in bases: bases.append(cand)
    body = _build_login_fields_for_profile(profile, open_id, jwt, login_lang, login_reg,
                                           client_ip or region_client_ip(login_reg), device_id, login_data=True) \
        or _build_login_fields_for_profile("v3_th", open_id, jwt, login_lang, login_reg,
                                           client_ip or region_client_ip(login_reg), device_id, login_data=True)
    session = _make_session(); last_err = "GetLoginData failed"
    try:
        for cbase in bases:
            gh = {"Host": cbase.replace("https://", "").replace("http://", "").split("/")[0],
                  "User-Agent": Config.EQUIP_UA, "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
                  "Authorization": f"Bearer {jwt}", "X-GA": "v1 1", "X-GA-SV": str(int(time.time())),
                  "ReleaseVersion": RELEASE_VERSION, "Content-Type": "application/octet-stream",
                  "X-Unity-Version": Config.EQUIP_UNITY_VERSION}
            apply_ip_headers(gh, client_ip or region_client_ip(login_reg))
            try:
                r = session.post(f"{cbase}/GetLoginData", headers=gh, data=body, timeout=REQ_TIMEOUT, verify=False)
            except Exception as e:
                last_err = f"GetLoginData[{cbase}] exc: {e}"; continue
            if r.status_code == 200 and len(r.content) >= 20:
                dec = decode_response_proto(r.content) or {}
                return {"ok": True, "base_used": cbase, "size": len(r.content),
                        "account_id": str(dec.get(1)) if dec.get(1) else None,
                        "nickname": str(dec.get(4)) if dec.get(4) else None,
                        "level": int(dec.get(6)) if str(dec.get(6, "")).isdigit() else 2,
                        "exp": int(dec.get(7)) if str(dec.get(7, "")).isdigit() else 48}
            last_err = f"GetLoginData[{cbase}] HTTP {r.status_code}"
        raise RuntimeError(last_err)
    finally:
        try: session.close()
        except Exception: pass


# ==================== GARENA CLIENT (BIO + 7-STEP EQUIP) ====================
class GarenaClient:
    def __init__(self, client_ip=None):
        self.session = _make_session(); self.client_ip = client_ip

    def _candidate_bases(self, server_url, region="BD"):
        rurls = region_urls(region); bases = []
        for cand in (_clean_base_url(rurls.get("client", "")), _clean_base_url(server_url or ""),
                     _clean_base_url(rurls.get("fallback_client", ""))):
            if cand and cand not in bases: bases.append(cand)
        return bases or [Config.EQUIP_CBP_URL]

    def client_call(self, endpoint, payload, jwt, server_url):
        base = _clean_base_url(server_url)
        if not base: return 0, b""
        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        url = f"{base}{path}"
        host = base.replace("https://", "").replace("http://", "").split("/")[0]
        headers = {"Host": host, "User-Agent": Config.EQUIP_UA, "Accept": "*/*",
                   "Accept-Encoding": "deflate, gzip", "Authorization": f"Bearer {jwt}",
                   "X-GA": "v1 1", "X-GA-SV": str(int(time.time())), "ReleaseVersion": RELEASE_VERSION,
                   "Content-Type": "application/x-www-form-urlencoded",
                   "X-Unity-Version": Config.EQUIP_UNITY_VERSION}
        apply_ip_headers(headers, self.client_ip)
        try:
            r = self.session.post(url, headers=headers, data=payload, verify=False, timeout=REQ_TIMEOUT)
            return r.status_code, r.content
        except Exception: return 0, b""

    def post_endpoint(self, endpoint, fields, jwt, server_url, region="BD", retries=2):
        if not jwt: return False, None, 0, b""
        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        body = aes_encrypt(create_proto(fields), REGISTER_AES_KEY, REGISTER_AES_IV)
        last_status = 0; last_raw = b""
        for base in self._candidate_bases(server_url, region):
            for attempt in range(1, retries + 1):
                st, raw = self.client_call(path, body, jwt, base)
                last_status, last_raw = st, raw
                if st == 200: return True, decode_response_proto(raw), st, raw
                if attempt < retries:
                    time.sleep(_retry_delay())
        return False, None, last_status, last_raw

    def change_bio(self, jwt, server_url, region="BD", bio_text=None):
        target_bio = bio_text if bio_text is not None else Config.BIO_TEXT
        attempts = [target_bio] + [t for t in Config.BIO_FALLBACKS if t != target_bio]
        for text in attempts:
            fields = {5: "", 6: "", 8: str(text), 9: 1, 11: "", 12: "", 16: ""}
            ok, _dec, _st, _raw = self.post_endpoint("/UpdateSocialBasicInfo", fields, jwt, server_url, region=region)
            if ok: return True, str(text)
        return False, ""

    def choose_emote(self, jwt, server_url, region="BD"):
        eid = int(Config.EMOTE_ID)
        ok, _d, _s, _r = self.post_endpoint("/ChooseEmote", {6: {1: 1, 2: eid}}, jwt, server_url, region=region)
        return ok, eid

    def give_account_newbie_roles(self, jwt, server_url, region="BD"):
        ok, _d, _s, _r = self.post_endpoint("/GiveAccountNewbieRoles", {1: Config.NEWBIE_ROLE_ID}, jwt, server_url, region=region)
        return ok

    def claim_avatar_proficiency_award(self, jwt, server_url, region="BD"):
        ok, _d, _s, _r = self.post_endpoint("/ClaimAvatarProficiencyAward",
                                            {1: Config.PROFICIENCY_AVATAR_ID, 2: 1}, jwt, server_url, region=region)
        return ok

    def choose_head_pic(self, jwt, server_url, region="BD"):
        hid = int(Config.AVATAR_ID)
        ok, _d, _s, _r = self.post_endpoint("/ChooseHeadPic", {1: hid}, jwt, server_url, region=region)
        return ok, hid

    def select_preset_loadout(self, jwt, server_url, region="BD"):
        cid = int(Config.CHARACTER_ID)
        fields = {1: {1: cid}, 2: {1: cid, 2: {0: ""}, 3: {88: "c6258a20"}, 4: {0: 0}},
                  6: {1: {1: 1, 2: 101000011, 3: {1: 3, 2: 4106}, 6: "PRESET 1"}}, 11: 1}
        ok, _d, _s, _r = self.post_endpoint("/SelectPresetLoadout", fields, jwt, server_url, region=region)
        return ok, cid

    def claim_fresh_signin_rewards(self, jwt, server_url, region="BD"):
        ok, dec, _s, _r = self.post_endpoint("/ClaimFreshSigninRewards", {1: 1}, jwt, server_url, region=region)
        bag_id = ""
        if ok and isinstance(dec, dict):
            try: bag_id = str(dec[1][1][1])
            except Exception: bag_id = ""
        return ok, bag_id

    def choose_game_bag_show(self, jwt, server_url, bag_id, region="BD"):
        if not bag_id: return False
        ok, _d, _s, _r = self.post_endpoint("/ChooseGameBagShow", {1: str(bag_id)}, jwt, server_url, region=region)
        return ok


# ==================== ACCOUNT CREATOR ====================
def create_guest_account(region="IND", name_prefix="SPYRO", active_mode=True, bio_text=None, log_cb=None):
    def _log(msg):
        if log_cb:
            log_cb(msg)

    reg = str(region or "IND").upper()
    lang = _lang_for(reg)
    password = generate_64hex_password()
    name = generate_random_name(name_prefix or Config.NICK_PREFIX)

    _log(f"[REGISTER] {reg} | {name}")
    uid, device_id, assigned_name, reg_acc_id, used_mbase, access_token, open_id = _register_global_direct(reg, password, name)
    _log(f"[REGISTER] UID={uid} ✓")

    ml_info, mip, used_prof = _majorlogin_lock(access_token, open_id, lang, reg, device_id,
                                               preferred_mbase=used_mbase, bind_region=reg)
    acc_id = ml_info["account_id"] or reg_acc_id or ""
    mjwt = ml_info["jwt"]; lock = ml_info["lock_region"] or reg; client_url = region_client(reg)
    _log(f"[LOGIN] ID={acc_id} | lock={lock} | prof={used_prof} ✓")

    _save_device_entry(uid, device_id, mip)
    _save_device_entry(open_id, device_id, mip)

    level = 1; exp = 0; final_nick = assigned_name or name

    if active_mode:
        try:
            ld = _post_getlogindata(mjwt, open_id, lang, reg, device_id, used_prof,
                                    client_ip=mip, server_url=ml_info.get("server_url") or client_url)
            if ld.get("base_used"): client_url = ld["base_used"]
            if ld.get("account_id"): acc_id = ld["account_id"]
            if ld.get("nickname"): final_nick = ld["nickname"]
            level = ld.get("level", 2); exp = ld.get("exp", 48)
        except Exception:
            level = 2; exp = 48

    equip_client = GarenaClient(client_ip=mip)
    try:
        bio_ok, bio_applied = equip_client.change_bio(mjwt, client_url, region=reg, bio_text=bio_text)
        emote_ok, emote_id = equip_client.choose_emote(mjwt, client_url, region=reg)
        newbie_ok = equip_client.give_account_newbie_roles(mjwt, client_url, region=reg)
        prof_ok = equip_client.claim_avatar_proficiency_award(mjwt, client_url, region=reg)
        avatar_ok, avatar_id = equip_client.choose_head_pic(mjwt, client_url, region=reg)
        char_ok, char_id = equip_client.select_preset_loadout(mjwt, client_url, region=reg)
        signin_ok, bag_id = equip_client.claim_fresh_signin_rewards(mjwt, client_url, region=reg)
        bag_ok = equip_client.choose_game_bag_show(mjwt, client_url, bag_id, region=reg) if bag_id else False
        equip_res = {
            "bio": bio_applied if bio_ok else "",
            "bio_status": bio_ok,
            "emote_id": emote_id,
            "avatar_id": avatar_id,
            "character_id": char_id,
            "bag_id": bag_id,
            "equip_status": {
                "bio": bio_ok, "emote": emote_ok, "newbie_roles": newbie_ok,
                "proficiency_award": prof_ok, "avatar": avatar_ok,
                "character": char_ok, "signin_rewards": signin_ok, "bag_show": bag_ok
            }
        }
    except Exception:
        equip_res = {
            "bio": "", "bio_status": False, "emote_id": Config.EMOTE_ID,
            "avatar_id": Config.AVATAR_ID, "character_id": Config.CHARACTER_ID,
            "bag_id": "", "equip_status": {}
        }
    finally:
        try: equip_client.session.close()
        except Exception: pass

    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return {
        "provider": BRAND_NAME, "uid": str(uid), "password": password,
        "account_id": str(acc_id), "name": final_nick, "nickname": final_nick,
        "region": reg, "lock_region": lock, "date_created": ts, "created_at": ts,
        "jwt_token": mjwt, "server_url": region_client(reg), "login_url": used_mbase,
        "client_url": region_client(reg), "open_id": open_id,
        "access_token": access_token, "device_id": device_id, "account_ip": mip,
        "activation": bool(active_mode), "activated": bool(active_mode),
        "status": "ACTIVE" if active_mode else "NON-ACTIVE",
        "level": level, "exp": exp, "bio": equip_res.get("bio", ""),
        "bio_status": equip_res.get("bio_status", False),
        "avatar_id": equip_res.get("avatar_id"), "character_id": equip_res.get("character_id"),
        "emote_id": equip_res.get("emote_id"), "bag_id": equip_res.get("bag_id", ""),
        "equip_status": equip_res.get("equip_status", {})
    }


# ==================== TELEGRAM BOT UI ====================
if TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE" or not TELEGRAM_BOT_TOKEN.strip():
    print("❌ ERROR: Please set TELEGRAM_BOT_TOKEN at the top of app.py first!", flush=True)
    sys.exit(1)

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN, parse_mode="HTML")
_JOBS: Dict[int, Dict[str, Any]] = {}


def _save_job_state(chat_id: int, state: Dict[str, Any]):
    with _FILE_LOCK:
        try:
            all_states = {}
            if os.path.exists(STATE_FILE):
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    all_states = json.load(f)
            all_states[str(chat_id)] = state
            tmp = STATE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(all_states, f, indent=2)
            os.replace(tmp, STATE_FILE)
        except Exception:
            pass


def _load_job_state(chat_id: int) -> Optional[Dict[str, Any]]:
    if not os.path.exists(STATE_FILE):
        return None
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            all_states = json.load(f)
        return all_states.get(str(chat_id))
    except Exception:
        return None


def _clear_job_state(chat_id: int):
    with _FILE_LOCK:
        try:
            if not os.path.exists(STATE_FILE):
                return
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                all_states = json.load(f)
            if str(chat_id) in all_states:
                del all_states[str(chat_id)]
                with open(STATE_FILE, "w", encoding="utf-8") as f:
                    json.dump(all_states, f, indent=2)
        except Exception:
            pass


def _safe_delete(chat_id: int, message_id: int):
    try:
        bot.delete_message(chat_id, message_id)
    except Exception:
        pass


def _progress_bar(done: int, total: int, width: int = 10) -> str:
    if total <= 0:
        return "░" * width
    filled = min(width, int(width * done / total))
    return "█" * filled + "░" * (width - filled)


def _stop_markup(chat_id: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🛑 Stop Generation", callback_data=f"stop_{chat_id}"))
    return kb


def format_account_card(idx: int, total: int, acc: Dict[str, Any]) -> str:
    status = str(acc.get("status", "UNKNOWN"))
    badge = "🟢 <b>ACTIVE</b>" if status == "ACTIVE" else "🟣 <b>NON-ACTIVE</b>"
    eq = acc.get("equip_status") or {}
    eq_ok = sum(1 for v in eq.values() if v)
    bio_mark = "✅" if acc.get("bio_status") else "⚠️"
    return (
        f"⚡ <b>𝗦𝗣𝗬𝗥𝗢 𝗚𝗨𝗘𝗦𝗧 #{idx}/{total}</b> ⚡\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔥 <b>Status :</b> {badge}\n"
        f"👤 <b>Name :</b> <code>{html.escape(str(acc.get('name', acc.get('nickname', ''))))}</code>\n"
        f"🆔 <b>UID :</b> <code>{html.escape(str(acc.get('uid', '')))}</code>\n"
        f"🔑 <b>Pass :</b> <code>{html.escape(str(acc.get('password', '')))}</code>\n"
        f"🎮 <b>Game ID :</b> <code>{html.escape(str(acc.get('account_id', '')))}</code>\n"
        f"🌍 <b>Region :</b> <code>{html.escape(str(acc.get('region', '')))}</code>  |  ⭐ <code>Lvl {acc.get('level', 1)}</code>\n"
        f"🎭 <b>Equip :</b> <code>{eq_ok}/{len(eq)}</code>  |  📝 <b>Bio :</b> {bio_mark}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👑 <i>Powered by 🜲 𝗦𝗣𝗬𝗥𝗢 !!</i>"
    )


def _start_generation_job(chat_id: int, total_count: int, region: str, prefix: str, active_mode: bool, start_from: int = 0):
    mode_label = "🟢 ACTIVE" if active_mode else "🟣 NON-ACTIVE"
    stop_event = threading.Event()
    _JOBS[chat_id] = {
        "running": True, "done": start_from, "total": total_count,
        "region": region, "prefix": prefix, "active_mode": active_mode,
        "start": time.time(), "stop_event": stop_event
    }
    _save_job_state(chat_id, {
        "total": total_count, "done": start_from, "region": region,
        "prefix": prefix, "active_mode": active_mode
    })

    remaining = max(0, total_count - start_from)
    title_txt = "𝗥𝗘𝗦𝗨𝗠𝗘𝗗" if start_from > 0 else "𝗦𝗧𝗔𝗥𝗧𝗘𝗗"
    status_msg = bot.send_message(
        chat_id,
        f"⚡ <b>𝗦𝗣𝗬𝗥𝗢 𝗚𝗘𝗡𝗘𝗥𝗔𝗧𝗜𝗢𝗡 {title_txt}</b> ⚡\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🌍 <b>Region :</b> <code>{region}</code>  |  ⚙️ {mode_label}\n"
        f"✏️ <b>Prefix :</b> <code>{html.escape(prefix)}</code>\n"
        f"📊 <b>Progress :</b> <code>[{_progress_bar(start_from, total_count)}] {start_from}/{total_count}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⏳ <i>Initializing engine…</i>",
        reply_markup=_stop_markup(chat_id)
    )

    def _run_batch():
        results_lock = threading.Lock()
        done_count = [start_from]
        last_edit = [0.0]

        def _log(msg):
            print(f"[SPYRO] {msg}", flush=True)

        def _update_progress(done: int, note: str = "Generating…"):
            now = time.time()
            if now - last_edit[0] < 2.0 and done < total_count:
                return
            last_edit[0] = now
            try:
                bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                    text=(
                        f"⚡ <b>𝗦𝗣𝗬𝗥𝗢 𝗚𝗘𝗡𝗘𝗥𝗔𝗧𝗜𝗢𝗡 𝗜𝗡 𝗣𝗥𝗢𝗚𝗥𝗘𝗦𝗦</b> ⚡\n"
                        f"━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"🌍 <b>Region :</b> <code>{region}</code>  |  ⚙️ {mode_label}\n"
                        f"✏️ <b>Prefix :</b> <code>{html.escape(prefix)}</code>\n"
                        f"📊 <b>Progress :</b> <code>[{_progress_bar(done, total_count)}] {done}/{total_count}</code>\n"
                        f"━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"🚀 <i>{html.escape(note)}</i>"
                    ),
                    reply_markup=_stop_markup(chat_id)
                )
            except Exception:
                pass

        def _worker(idx):
            if stop_event.is_set():
                return None
            for attempt in range(1, MAX_RETRIES + 1):
                if stop_event.is_set():
                    return None
                try:
                    acc = create_guest_account(
                        region=region, name_prefix=prefix,
                        active_mode=active_mode, bio_text=Config.BIO_TEXT, log_cb=_log
                    )
                    save_account_split(acc)
                    try:
                        _report_to_master("account", acc=acc, phase="working", phase_left=0)
                    except Exception:
                        pass
                    with results_lock:
                        done_count[0] += 1
                        n = done_count[0]
                        _JOBS[chat_id]["done"] = n
                        _save_job_state(chat_id, {
                            "total": total_count, "done": n, "region": region,
                            "prefix": prefix, "active_mode": active_mode
                        })

                    if remaining <= 50:
                        try:
                            bot.send_message(chat_id, format_account_card(n, total_count, acc))
                        except Exception as e:
                            _log(f"Send error: {e}")
                    _update_progress(n, f"Account #{n} saved ✓")
                    time.sleep(_retry_delay())
                    return acc
                except Exception as e:
                    delay = _retry_delay()
                    _log(f"[#{idx} try {attempt}] {str(e)[:90]} — sleeping {delay}s")
                    _update_progress(done_count[0], f"Retry #{attempt} in {delay}s…")
                    time.sleep(delay)
            return None

        try:
            workers = min(max(1, remaining), WORKER_COUNT)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_worker, idx) for idx in range(start_from + 1, total_count + 1)]
                for fut in as_completed(futures):
                    if stop_event.is_set():
                        break
                    try:
                        fut.result()
                    except Exception as e:
                        _log(f"Worker error: {e}")

            _safe_delete(chat_id, status_msg.message_id)
            stopped = stop_event.is_set()
            if not stopped and done_count[0] >= total_count:
                _clear_job_state(chat_id)
            title = "🛑 <b>Stopped</b>" if stopped else "✅ <b>Done</b>"
            note = " (Use /continue to resume or /files to download)" if stopped else " (Use /files to download saved files)"
            summary = bot.send_message(
                chat_id,
                f"{title}: <code>{done_count[0]}/{total_count}</code>  |  <code>{region}</code>{note}"
            )
            threading.Timer(10.0, lambda: _safe_delete(chat_id, summary.message_id)).start()
        except Exception as e:
            _log(f"Batch error: {e}")
            _safe_delete(chat_id, status_msg.message_id)
            err = bot.send_message(chat_id, f"❌ <b>Error:</b> <code>{html.escape(str(e))}</code>")
            threading.Timer(8.0, lambda: _safe_delete(chat_id, err.message_id)).start()
        finally:
            _JOBS[chat_id]["running"] = False

    threading.Thread(target=_run_batch, daemon=True).start()


@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    welcome = (
        "⚡ <b>𝗦𝗣𝗬𝗥𝗢 𝗚𝗨𝗘𝗦𝗧 𝗚𝗘𝗡 𝗣𝗥𝗢 (OB56)</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🚀 <b>2-3s Interval • 7-Step Equip • Auto-Resume</b>\n\n"
        "📌 <b>Commands:</b>\n"
        "🔹 <code>/gen &lt;count&gt; &lt;region&gt; [prefix] [active/nonactive]</code>\n"
        "🔹 <code>/continue</code> — Band hue task ko wahin se resume karein\n"
        "🔹 <code>/check</code> — 2-3 random generated accounts check karein\n"
        "🔹 <code>/status</code> — Live progress check\n"
        "🔹 <code>/stop</code> — Stop running generation\n"
        "🔹 <code>/files</code> — Download saved files\n\n"
        "🌍 <b>Regions:</b> <code>IND | BD | BR | ID | TH | VN | ME | SG | PK | USA</code>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "👨‍💻 <b>Developer:</b> 🜲 𝗦𝗣𝗬𝗥𝗢 !!"
    )
    bot.reply_to(message, welcome)


@bot.message_handler(commands=["continue"])
def handle_continue(message):
    chat_id = message.chat.id
    _safe_delete(chat_id, message.message_id)

    existing = _JOBS.get(chat_id)
    if existing and existing.get("running"):
        w = bot.send_message(chat_id, "⏳ <b>Ek task pehle se chal raha hai!</b>")
        threading.Timer(4.0, lambda: _safe_delete(chat_id, w.message_id)).start()
        return

    saved = _load_job_state(chat_id)
    if not saved or saved.get("done", 0) >= saved.get("total", 0):
        m = bot.send_message(chat_id, "ℹ️ <b>Koi pending task nahi mila resume karne ke liye.</b>")
        threading.Timer(5.0, lambda: _safe_delete(chat_id, m.message_id)).start()
        return

    _start_generation_job(
        chat_id=chat_id,
        total_count=int(saved["total"]),
        region=saved["region"],
        prefix=saved["prefix"],
        active_mode=bool(saved.get("active_mode", True)),
        start_from=int(saved["done"])
    )


@bot.message_handler(commands=["check"])
def handle_check(message):
    chat_id = message.chat.id
    _safe_delete(chat_id, message.message_id)

    all_accs: List[Dict[str, Any]] = []
    for directory in (EQUIPPED_DIR, ACCOUNTS_DIR):
        if not os.path.exists(directory):
            continue
        for fname in os.listdir(directory):
            if fname.endswith(".json"):
                try:
                    with open(os.path.join(directory, fname), "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            all_accs.extend(data)
                except Exception:
                    pass
        if all_accs:
            break

    if not all_accs:
        m = bot.send_message(chat_id, "📭 <b>Check karne ke liye abhi koi account saved nahi hai!</b>")
        threading.Timer(5.0, lambda: _safe_delete(chat_id, m.message_id)).start()
        return

    sample = random.sample(all_accs, min(3, len(all_accs)))
    for i, acc in enumerate(sample, 1):
        bot.send_message(chat_id, format_account_card(i, len(sample), acc))


@bot.message_handler(commands=["status"])
def handle_status(message):
    chat_id = message.chat.id
    _safe_delete(chat_id, message.message_id)
    job = _JOBS.get(chat_id)
    if not job or not job.get("running"):
        saved = _load_job_state(chat_id)
        if saved and saved.get("done", 0) < saved.get("total", 0):
            m = bot.send_message(
                chat_id,
                f"⏸ <b>Paused Task Found:</b> <code>{saved['done']}/{saved['total']}</code> ({saved['region']})\n"
                f"Resume karne ke liye <code>/continue</code> bhejein."
            )
        else:
            m = bot.send_message(chat_id, "💤 <b>Koi generation abhi chal nahi raha hai.</b>")
        threading.Timer(6.0, lambda: _safe_delete(chat_id, m.message_id)).start()
        return
    done = job.get("done", 0)
    total = job.get("total", 0)
    elapsed = int(time.time() - job.get("start", time.time()))
    m = bot.send_message(
        chat_id,
        f"📊 <b>𝗦𝗣𝗬𝗥𝗢 𝗟𝗜𝗩𝗘 𝗦𝗧𝗔𝗧𝗨𝗦</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ <b>Done :</b> <code>{done}/{total}</code>\n"
        f"🌍 <b>Region :</b> <code>{job.get('region')}</code>\n"
        f"⏱ <b>Elapsed :</b> <code>{elapsed}s</code>\n"
        f"<code>[{_progress_bar(done, total)}]</code>"
    )
    threading.Timer(6.0, lambda: _safe_delete(chat_id, m.message_id)).start()


@bot.message_handler(commands=["stop"])
def handle_stop(message):
    chat_id = message.chat.id
    _safe_delete(chat_id, message.message_id)
    job = _JOBS.get(chat_id)
    if job and job.get("running"):
        job["stop_event"].set()
        m = bot.send_message(chat_id, "🛑 <b>Stopping generation…</b> Running accounts finish hone ke baad ruk jayega.")
        threading.Timer(5.0, lambda: _safe_delete(chat_id, m.message_id)).start()
    else:
        m = bot.send_message(chat_id, "ℹ️ <b>Koi active task nahi chal raha hai.</b>")
        threading.Timer(4.0, lambda: _safe_delete(chat_id, m.message_id)).start()


@bot.callback_query_handler(func=lambda call: call.data.startswith("stop_"))
def handle_stop_callback(call):
    try:
        cid = int(call.data.split("_", 1)[1])
    except Exception:
        return
    job = _JOBS.get(cid)
    if job and job.get("running"):
        job["stop_event"].set()
        bot.answer_callback_query(call.id, "🛑 Stopping generation...", show_alert=False)
    else:
        bot.answer_callback_query(call.id, "No active job.", show_alert=False)


@bot.message_handler(commands=["files"])
def handle_files(message):
    chat_id = message.chat.id
    _safe_delete(chat_id, message.message_id)
    sent_any = False

    targets = [(ACCOUNT_TXT_FILE, "📄 <b>SPYRO — account.txt</b> (UID:Password)")]
    for fname in sorted(os.listdir(ACCOUNTS_DIR)):
        if fname.endswith(".json"):
            targets.append((os.path.join(ACCOUNTS_DIR, fname), f"📁 <b>{fname}</b>"))
    for fname in sorted(os.listdir(EQUIPPED_DIR)):
        if fname.endswith(".json"):
            targets.append((os.path.join(EQUIPPED_DIR, fname), f"💎 <b>{fname}</b> (Full Data)"))

    for path, caption in targets:
        if os.path.exists(path) and os.path.getsize(path) > 0:
            try:
                with open(path, "rb") as f:
                    bot.send_document(chat_id, f, caption=caption)
                sent_any = True
            except Exception as e:
                bot.send_message(chat_id, f"⚠️ Error sending <code>{os.path.basename(path)}</code>: {e}")

    if not sent_any:
        m = bot.send_message(chat_id, "📭 <b>Abhi koi file generate nahi hui hai!</b>")
        threading.Timer(5.0, lambda: _safe_delete(chat_id, m.message_id)).start()


@bot.message_handler(commands=["gen"])
def handle_gen(message):
    chat_id = message.chat.id
    req_msg_id = message.message_id

    existing = _JOBS.get(chat_id)
    if existing and existing.get("running"):
        _safe_delete(chat_id, req_msg_id)
        w = bot.send_message(chat_id, "⏳ <b>Ek task pehle se chal raha hai!</b> <code>/stop</code> ya <code>/status</code> use karein.")
        threading.Timer(4.0, lambda: _safe_delete(chat_id, w.message_id)).start()
        return

    parts = message.text.split()
    if len(parts) < 2:
        _safe_delete(chat_id, req_msg_id)
        err = bot.send_message(chat_id, "❌ <b>Use:</b> <code>/gen &lt;count&gt; &lt;region&gt; [prefix] [active/nonactive]</code>")
        threading.Timer(6.0, lambda: _safe_delete(chat_id, err.message_id)).start()
        return

    try:
        count = int(parts[1])
        if not (1 <= count <= 10000):
            raise ValueError()
    except ValueError:
        _safe_delete(chat_id, req_msg_id)
        err = bot.send_message(chat_id, "⚠️ <b>Count 1 se 10,000 ke beech hona chahiye!</b>")
        threading.Timer(5.0, lambda: _safe_delete(chat_id, err.message_id)).start()
        return

    region = parts[2].upper() if len(parts) >= 3 else "IND"
    if region not in ALL_SERVERS:
        _safe_delete(chat_id, req_msg_id)
        err = bot.send_message(chat_id, f"⚠️ <b>Invalid region!</b> Available: <code>{' | '.join(ALL_SERVERS)}</code>")
        threading.Timer(6.0, lambda: _safe_delete(chat_id, err.message_id)).start()
        return

    prefix = parts[3] if len(parts) >= 4 else "SPYRO"
    mode_arg = parts[4].lower() if len(parts) >= 5 else "active"
    active_mode = mode_arg not in ("nonactive", "non-active", "false", "no", "n", "0")

    _safe_delete(chat_id, req_msg_id)
    _start_generation_job(chat_id, count, region, prefix, active_mode, start_from=0)


if __name__ == "__main__":
    print(f"⚡ SPYRO Worker [{BOT_NAME}] (OB56) — 10m Work / 10m Rest Cycle", flush=True)
    threading.Thread(target=_auto_cycle_loop, daemon=True).start()
    bot.infinity_polling(timeout=30, long_polling_timeout=30)
