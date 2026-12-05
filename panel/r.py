#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nexus VIP: tum Nexus botlarini tek pencereden yoneten lisans paneli."""

from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import urlparse


BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
SETTINGS_FILE = BASE_DIR / "unified_panel_settings.json"
GENERATED_ROOT = BASE_DIR / "generated_vip_scripts"
GENERATED_ROOT.mkdir(exist_ok=True)
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Mevcut loader'lar korunur. Boylece eski botlardaki ozel CAPTCHA, tamper ve
# hesap tanima davranislari ortak panelde yeniden yazilip bozulmaz.
import d as miner_panel  # noqa: E402
import e as zuncia_panel  # noqa: E402
import o as crop_panel  # noqa: E402
import t as aztla_panel  # noqa: E402

CRYPTO_TEMPLATE = crop_panel.CLIENT_TEMPLATE
CRYPTO_EMBED = crop_panel.embed_bot_for_loader
import p as lightning_panel  # noqa: E402
LIGHTNING_TEMPLATE = crop_panel.CLIENT_TEMPLATE
LIGHTNING_EMBED = crop_panel.embed_bot_for_loader
crop_panel.CLIENT_TEMPLATE = CRYPTO_TEMPLATE
crop_panel.embed_bot_for_loader = CRYPTO_EMBED


DEFAULT_SERVER = "https://nexus-active-passive.yakuptoraman588.workers.dev"
COLORS = {
    "bg": "#060913", "panel": "#0c1325", "panel2": "#111b31", "line": "#21345b",
    "text": "#eaf2ff", "muted": "#8292b5", "cyan": "#24e6ff", "violet": "#9a6cff",
    "green": "#4dff9b", "red": "#ff5577", "gold": "#ffc857",
}


@dataclass(frozen=True)
class AppSpec:
    key: str
    title: str
    icon: str
    prefix: str
    bot_path: Path
    template: str
    embedded: bool = False


def bee_template() -> str:
    source = miner_panel.CLIENT_TEMPLATE
    source = source.replace("minerbytsfree", "nexus_beemining")
    source = source.replace("MinerByts", "BeeMining")
    source = source.replace("Nexus Free Bot", "BeeMining Nexus Bot")
    source = source.replace("VIP ACCESS PANEL", "BEE MINING PRIVATE ACCESS")
    source = source.replace("UNLOCK BOT", "UNLOCK BEE BOT")
    source = source.replace("https://minerbyts.com/games*", "https://beemining.online/*")
    source = source.replace("// @match        https://minerbyts.com/ptc*\n", "")
    source = source.replace("apiUrl('/api/", "apiUrl('/beemining/api/")
    # The downloaded bot expects Tampermonkey's unsafeWindow variable. An
    # indirect eval runs in the page global where that name does not exist.
    # Pass the real page window explicitly into the downloaded Bee bot.
    source = source.replace("(0, eval)(code);", "(new Function('unsafeWindow', code))(window);")
    return source


APPS = (
    AppSpec("minerbyts", "MinerByts", "⛏", "", ROOT_DIR / "botfree.txt", miner_panel.CLIENT_TEMPLATE),
    AppSpec("zuncia", "Zuncia", "⚡", "/zuncia", Path(zuncia_panel.BOT_FILE), zuncia_panel.CLIENT_TEMPLATE),
    AppSpec("aztlacoin", "AztlaCoin", "🪙", "/aztlacoin", ROOT_DIR / ".codex" / "botazalt.txt", aztla_panel.CLIENT_TEMPLATE),
    AppSpec("cryptocrops", "CryptoCrops", "🌾", "/cryptocrops", ROOT_DIR / ".codex" / "yenı data.txt", CRYPTO_TEMPLATE, True),
    AppSpec("lightningminer", "LightningMiner", "⚡", "/lightningminer", ROOT_DIR / "BotLig.txt", LIGHTNING_TEMPLATE, True),
    AppSpec("beemining", "BeeMining", "🐝", "/beemining", ROOT_DIR / "bot444.txt", bee_template()),
)


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def migrated_settings() -> dict:
    data = {"server_url": DEFAULT_SERVER, "admin_token": "", "bots": {}}
    for legacy in ("panel_settings.json", "cryptocrops_ultra_panel_settings.json", "lightningminer_panel_settings.json", "aztlacoin_panel_settings.json", "zuncia_panel_settings.json"):
        old = read_json(BASE_DIR / legacy, {})
        if old.get("server_url"):
            data["server_url"] = old["server_url"]
        if old.get("admin_token"):
            data["admin_token"] = old["admin_token"]
            break
    current = read_json(SETTINGS_FILE, {})
    data.update({k: v for k, v in current.items() if k != "bots"})
    data["bots"] = {**data["bots"], **current.get("bots", {})}
    return data


def api_json(method: str, url: str, payload=None, admin_token: str = "") -> dict:
    # Cloudflare 1010 rejects Python urllib's default signature. The panel is a
    # desktop administrator client, so identify it with the same stable browser
    # headers used by the generated userscripts.
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
        "Sec-CH-UA": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
        "Sec-CH-UA-Mobile": "?0",
        "Sec-CH-UA-Platform": '"Windows"',
    }
    if admin_token:
        headers["X-Admin-Token"] = admin_token
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urlrequest.Request(url, data=body, headers=headers, method=method)
    try:
        with urlrequest.urlopen(req, timeout=35) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urlerror.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
            raise RuntimeError(data.get("detail") or data.get("error") or f"HTTP {exc.code}")
        except json.JSONDecodeError:
            raise RuntimeError(f"HTTP {exc.code}: {raw[:240]}") from exc
    except urlerror.URLError as exc:
        raise RuntimeError(f"Sunucu baglantisi kurulamadi: {exc.reason}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Sunucu JSON yerine gecersiz cevap verdi") from exc


def safe_name(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in value.strip())
    return cleaned or "User"


def render_script(spec: AppSpec, name: str, client_id: str, script_id: str, server_url: str, bot_source: str) -> str:
    host = urlparse(server_url).netloc
    if spec.embedded:
        previous_template = crop_panel.CLIENT_TEMPLATE
        previous_embed = crop_panel.embed_bot_for_loader
        try:
            crop_panel.CLIENT_TEMPLATE = spec.template
            crop_panel.embed_bot_for_loader = LIGHTNING_EMBED if spec.key == "lightningminer" else CRYPTO_EMBED
            return crop_panel.render_client_script(name, client_id, script_id, server_url, bot_source)
        finally:
            crop_panel.CLIENT_TEMPLATE = previous_template
            crop_panel.embed_bot_for_loader = previous_embed
    return (spec.template
            .replace("__CLIENT_NAME__", name)
            .replace("__CLIENT_ID__", client_id)
            .replace("__SCRIPT_ID__", script_id)
            .replace("__SERVER_URL__", server_url)
            .replace("__SERVER_HOST__", host)
            .replace("__CREATED_AT__", datetime.now(timezone.utc).isoformat()))


class BotTab(ttk.Frame):
    def __init__(self, master, panel: "VipPanel", spec: AppSpec):
        super().__init__(master, style="Page.TFrame")
        self.panel, self.spec, self.rows = panel, spec, []
        saved_path = panel.settings.get("bots", {}).get(spec.key, {}).get("path", str(spec.bot_path))
        self.path_var = tk.StringVar(value=saved_path)
        self.name_var = tk.StringVar(value="User1")
        self.key_var = tk.StringVar()
        self.multi_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Hazir")
        self._build()

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        hero = tk.Frame(self, bg=COLORS["panel"], highlightbackground=COLORS["line"], highlightthickness=1)
        hero.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        tk.Label(hero, text=f"{self.spec.icon}  {self.spec.title.upper()}", bg=COLORS["panel"], fg=COLORS["text"], font=("Segoe UI Semibold", 18)).pack(side="left", padx=18, pady=14)
        tk.Label(hero, textvariable=self.status_var, bg=COLORS["panel"], fg=COLORS["cyan"], font=("Consolas", 10)).pack(side="right", padx=18)

        tools = tk.Frame(self, bg=COLORS["panel2"], highlightbackground=COLORS["line"], highlightthickness=1)
        tools.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        tools.columnconfigure(1, weight=1)
        tk.Label(tools, text="BOT PAKETİ", bg=COLORS["panel2"], fg=COLORS["muted"], font=("Segoe UI Semibold", 9)).grid(row=0, column=0, padx=(14, 8), pady=12)
        tk.Entry(tools, textvariable=self.path_var, bg="#070c18", fg=COLORS["text"], insertbackground=COLORS["cyan"], relief="flat").grid(row=0, column=1, sticky="ew", ipady=7)
        self.panel.button(tools, "📁 Seç", self.browse, "ghost").grid(row=0, column=2, padx=7)
        self.panel.button(tools, "☁ Sunucuya Yükle", self.upload_bot, "cyan").grid(row=0, column=3, padx=(0, 12))

        body = tk.Frame(self, bg=COLORS["bg"])
        body.grid(row=2, column=0, sticky="nsew", padx=16, pady=(8, 14))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=3)
        body.rowconfigure(0, weight=1)
        create = tk.Frame(body, bg=COLORS["panel"], highlightbackground=COLORS["line"], highlightthickness=1)
        create.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(create, text="✦ YENİ ERİŞİM", bg=COLORS["panel"], fg=COLORS["violet"], font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=16, pady=(18, 12))
        self._field(create, "Kullanıcı", self.name_var)
        self._field(create, "Özel key (boş = otomatik)", self.key_var)
        tk.Checkbutton(create, text="Çoklu hesap", variable=self.multi_var, bg=COLORS["panel"], fg=COLORS["text"], selectcolor="#0a1020", activebackground=COLORS["panel"], activeforeground=COLORS["cyan"]).pack(anchor="w", padx=16, pady=8)
        self.panel.button(create, "✨ LİSANS + SCRIPT ÜRET", self.create_license, "violet").pack(fill="x", padx=16, pady=(10, 7), ipady=6)
        self.panel.button(create, "⟳ Listeyi Yenile", self.refresh, "ghost").pack(fill="x", padx=16, pady=6)
        self.panel.button(create, "🗑 Tüm Lisansları Sil", self.delete_all, "danger").pack(fill="x", padx=16, pady=6)

        listing = tk.Frame(body, bg=COLORS["panel"], highlightbackground=COLORS["line"], highlightthickness=1)
        listing.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        listing.columnconfigure(0, weight=1)
        listing.rowconfigure(1, weight=1)
        tk.Label(listing, text="LİSANS KASASI", bg=COLORS["panel"], fg=COLORS["green"], font=("Segoe UI Semibold", 12)).grid(row=0, column=0, sticky="w", padx=15, pady=13)
        cols = ("name", "key", "state", "online", "account", "seen")
        self.tree = ttk.Treeview(listing, columns=cols, show="headings", style="Vault.Treeview", selectmode="browse")
        heads = (("name", "Kullanıcı", 125), ("key", "Key", 220), ("state", "Lisans", 80), ("online", "Bağlantı", 80), ("account", "Hesap", 120), ("seen", "Son Görülme", 150))
        for col, text, width in heads:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=12)
        self.tree.bind("<Button-3>", self.open_context_menu)
        self.tree.bind("<Double-1>", lambda _event: self.copy_key())
        self.context_menu = tk.Menu(self, tearoff=False, bg="#101a30", fg=COLORS["text"], activebackground="#275080", activeforeground="white", bd=0)
        self.context_menu.add_command(label="📋  Key'i Kopyala", command=self.copy_key)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="⏻  Aktif / Pasif", command=self.toggle)
        self.context_menu.add_command(label="🔑  Key Değiştir", command=self.rotate_key)
        self.context_menu.add_command(label="↺  Hesap Bağını Sıfırla", command=self.reset_account)
        self.context_menu.add_command(label="🛡  F12 Damgasını Temizle", command=self.clear_tamper)
        self.context_menu.add_command(label="📂  Script Konumunu Aç", command=self.open_script_location)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="🗑  Lisansı Sil", command=self.delete)
        actions = tk.Frame(listing, bg=COLORS["panel"])
        actions.grid(row=2, column=0, sticky="ew", padx=12, pady=12)
        for text, command, kind in (("📋 Key", self.copy_key, "ghost"), ("⏻ Aktif/Pasif", self.toggle, "cyan"), ("🔑 Key Değiştir", self.rotate_key, "violet"), ("↺ Hesabı Sıfırla", self.reset_account, "ghost"), ("F12 Temizle", self.clear_tamper, "ghost"), ("🗑 Sil", self.delete, "danger")):
            self.panel.button(actions, text, command, kind).pack(side="left", padx=(0, 6))

    def _field(self, parent, label, variable):
        tk.Label(parent, text=label, bg=COLORS["panel"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(7, 3))
        tk.Entry(parent, textvariable=variable, bg="#070c18", fg=COLORS["text"], insertbackground=COLORS["cyan"], relief="flat").pack(fill="x", padx=16, ipady=8)

    def endpoint(self, path: str) -> str:
        return self.panel.server_url.get().strip().rstrip("/") + self.spec.prefix + path

    def call(self, method, path, payload=None):
        return api_json(method, self.endpoint(path), payload, self.panel.admin_token.get().strip())

    def busy(self, text, job):
        self.status_var.set(text)
        self.panel.run_job(job, lambda error: self.status_var.set("Hata: " + str(error) if error else "✓ Hazır"))

    def browse(self):
        picked = filedialog.askopenfilename(title=f"{self.spec.title} bot dosyası", filetypes=(("Bot kaynak", "*.txt *.js"), ("Tümü", "*.*")))
        if picked:
            self.path_var.set(picked)
            self.panel.save_settings()

    def bot_source(self) -> tuple[Path, str]:
        path = Path(self.path_var.get().strip())
        if not path.is_file():
            raise RuntimeError(f"Bot dosyası bulunamadı: {path}")
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            raise RuntimeError("Bot dosyası boş")
        return path, content

    def upload_bot_sync(self) -> dict:
        path, content = self.bot_source()
        result = self.call("POST", "/admin/bot/upload", {"file_name": path.name, "content": content})
        if not result.get("success"):
            raise RuntimeError(result.get("error") or "Bot yüklenemedi")
        return result

    def upload_bot(self):
        def job():
            result = self.upload_bot_sync()
            version = (result.get("bot") or {}).get("version", "?")
            self.panel.log(f"{self.spec.icon} {self.spec.title} bot paketi yüklendi · v{version}")
            self.panel.save_settings()
        self.busy("Bot yükleniyor…", job)

    def create_license(self):
        def job():
            path, content = self.bot_source()
            self.upload_bot_sync()
            name = self.name_var.get().strip() or self.next_name()
            client_id, script_id = secrets.token_hex(16), secrets.token_hex(12)
            payload = {"name": name, "active": True, "multi_account": bool(self.multi_var.get()), "allowed_client_id": client_id}
            if self.key_var.get().strip():
                payload["key"] = self.key_var.get().strip()
            result = self.call("POST", "/admin/license/create", payload)
            if not result.get("success"):
                raise RuntimeError(result.get("error") or "Lisans oluşturulamadı")
            license_row = result["license"]
            script = render_script(self.spec, name, client_id, script_id, self.panel.server_url.get().strip().rstrip("/"), content)
            out_dir = GENERATED_ROOT / self.spec.key
            out_dir.mkdir(parents=True, exist_ok=True)
            output = out_dir / f"{safe_name(name)}_{client_id[:8]}.user.js"
            output.write_text(script, encoding="utf-8")
            index_path = out_dir / "index.json"
            index = read_json(index_path, {})
            index[str(license_row.get("id") or "")] = str(output)
            write_json(index_path, index)
            if self.spec.embedded:
                package = {"license_id": license_row.get("id", ""), "client_id": client_id, "script_id": script_id, "content": script}
                published = self.call("POST", "/admin/script/upload", package)
                if not published.get("success"):
                    raise RuntimeError(published.get("error") or "Script güncelleme kanalı açılamadı")
            self.panel.log(f"{self.spec.icon} {self.spec.title} · {name} lisansı ve script hazır: {output.name}")
            self.panel.after(0, lambda: self._created(output, license_row.get("key", "")))
        self.busy("Lisans ve script hazırlanıyor…", job)

    def _created(self, output: Path, key: str):
        self.key_var.set("")
        self.name_var.set(self.next_name())
        self.refresh()
        messagebox.showinfo("Nexus VIP", f"{self.spec.title} erişimi hazır.\n\nScript: {output}\nKey: {key}")

    def refresh(self):
        def job():
            result = self.call("GET", "/admin/licenses")
            if not result.get("success"):
                raise RuntimeError(result.get("error") or "Liste alınamadı")
            self.rows = list(result.get("licenses") or [])
            self.panel.after(0, self.draw_rows)
        self.busy("Lisanslar okunuyor…", job)

    def draw_rows(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in self.rows:
            state = "F12" if row.get("tamper_detected") else ("Aktif" if row.get("active", True) else "Pasif")
            online = "● Online" if row.get("online") else "○ Offline"
            account = row.get("account_id") or ("Çoklu" if row.get("multi_account") else "—")
            seen = str(row.get("last_seen_at") or "—").replace("T", " ")[:19]
            self.tree.insert("", "end", iid=str(row.get("id")), values=(row.get("name", ""), row.get("key", ""), state, online, account, seen))
        self.status_var.set(f"✓ {len(self.rows)} lisans")

    def selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Nexus VIP", "Önce bir lisans seç.")
            return None
        wanted = selected[0]
        return next((row for row in self.rows if str(row.get("id")) == wanted), None)

    def open_context_menu(self, event):
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        self.tree.selection_set(row_id)
        self.tree.focus(row_id)
        self.context_menu.tk_popup(event.x_root, event.y_root)

    def open_script_location(self):
        row = self.selected()
        if not row:
            return
        out_dir = GENERATED_ROOT / self.spec.key
        index = read_json(out_dir / "index.json", {})
        script = Path(str(index.get(str(row.get("id") or ""), "")))
        target = script.parent if script.is_file() else out_dir
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target))

    def next_name(self):
        used = {str(x.get("name", "")).lower() for x in self.rows}
        number = 1
        while f"user{number}" in used:
            number += 1
        return f"User{number}"

    def mutate(self, path, payload, message):
        def job():
            result = self.call("POST", path, payload)
            if not result.get("success"):
                raise RuntimeError(result.get("error") or "İşlem başarısız")
            self.panel.log(f"{self.spec.icon} {self.spec.title} · {message}")
            self.panel.after(0, self.refresh)
        self.busy("İşleniyor…", job)

    def copy_key(self):
        row = self.selected()
        if row:
            self.clipboard_clear(); self.clipboard_append(row.get("key", "")); self.status_var.set("Key panoya kopyalandı")

    def toggle(self):
        row = self.selected()
        if row:
            self.mutate("/admin/license/toggle", {"license_id": row["id"], "active": not row.get("active", True)}, "lisans durumu değişti")

    def rotate_key(self):
        row = self.selected()
        if not row: return
        value = simpledialog.askstring("Key Değiştir", "Yeni key:", initialvalue=row.get("key", ""), parent=self)
        if value and value.strip():
            self.mutate("/admin/license/key", {"license_id": row["id"], "key": value.strip()}, "key değiştirildi")

    def reset_account(self):
        row = self.selected()
        if row:
            self.mutate("/admin/license/toggle", {"license_id": row["id"], "reset_account": True}, "hesap bağı sıfırlandı")

    def clear_tamper(self):
        row = self.selected()
        if row:
            self.mutate("/admin/license/tamper-clear", {"license_id": row["id"]}, "F12 damgası temizlendi")

    def delete(self):
        row = self.selected()
        if row and messagebox.askyesno("Lisansı Sil", f"{row.get('name')} lisansı silinsin mi?", parent=self):
            self.mutate("/admin/license/delete", {"license_id": row["id"]}, "lisans silindi")

    def delete_all(self):
        if not self.rows:
            return
        if not messagebox.askyesno("Toplu Sil", f"Yalnız {self.spec.title} alanındaki {len(self.rows)} lisans silinecek. Devam?", parent=self):
            return
        def job():
            failures = 0
            for row in list(self.rows):
                result = self.call("POST", "/admin/license/delete", {"license_id": row.get("id", "")})
                failures += 0 if result.get("success") else 1
            self.panel.log(f"{self.spec.icon} {self.spec.title} · toplu silme tamamlandı; hata={failures}")
            self.panel.after(0, self.refresh)
        self.busy("Lisanslar siliniyor…", job)


class VipPanel(tk.Tk):
    def __init__(self):
        super().__init__()
        self.settings = migrated_settings()
        self.server_url = tk.StringVar(value=self.settings.get("server_url", DEFAULT_SERVER))
        self.admin_token = tk.StringVar(value=self.settings.get("admin_token", ""))
        self.title("NEXUS VIP CONTROL CENTER")
        self.geometry("1320x820")
        self.minsize(1080, 680)
        self.configure(bg=COLORS["bg"])
        self._style()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(250, self._pulse)
        self.after(500, self.refresh_current)

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Page.TFrame", background=COLORS["bg"])
        style.configure("Vip.TNotebook", background=COLORS["bg"], borderwidth=0, tabmargins=(10, 8, 10, 0))
        style.configure("Vip.TNotebook.Tab", background=COLORS["panel"], foreground=COLORS["muted"], padding=(18, 11), borderwidth=0, font=("Segoe UI Semibold", 10))
        style.map("Vip.TNotebook.Tab", background=[("selected", COLORS["panel2"])], foreground=[("selected", COLORS["cyan"])])
        style.configure("Vault.Treeview", background="#091020", fieldbackground="#091020", foreground=COLORS["text"], rowheight=31, borderwidth=0)
        style.configure("Vault.Treeview.Heading", background="#14213b", foreground=COLORS["cyan"], relief="flat", font=("Segoe UI Semibold", 9))
        style.map("Vault.Treeview", background=[("selected", "#243b67")], foreground=[("selected", "#ffffff")])

    def _build(self):
        header = tk.Frame(self, bg="#080e1d", height=84, highlightbackground=COLORS["line"], highlightthickness=1)
        header.pack(fill="x")
        brand = tk.Frame(header, bg="#080e1d")
        brand.pack(side="left", padx=22, pady=13)
        self.led = tk.Label(brand, text="●", bg="#080e1d", fg=COLORS["cyan"], font=("Segoe UI", 20))
        self.led.pack(side="left", padx=(0, 9))
        block = tk.Frame(brand, bg="#080e1d"); block.pack(side="left")
        tk.Label(block, text="NEXUS VIP", bg="#080e1d", fg=COLORS["text"], font=("Segoe UI Semibold", 19)).pack(anchor="w")
        tk.Label(block, text="MULTI-BOT LICENSE & DEPLOYMENT CORE", bg="#080e1d", fg=COLORS["violet"], font=("Consolas", 8)).pack(anchor="w")
        connect = tk.Frame(header, bg="#080e1d"); connect.pack(side="right", padx=22, pady=13)
        live = tk.Frame(connect, bg="#0d2b25", highlightbackground="#235f50", highlightthickness=1)
        live.pack(side="left", padx=6)
        tk.Label(live, text="●", bg="#0d2b25", fg=COLORS["green"], font=("Segoe UI", 11)).pack(side="left", padx=(12, 5), pady=9)
        tk.Label(live, text="CANLI SUNUCU", bg="#0d2b25", fg="#b9ffe0", font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 12))
        badge = tk.Frame(connect, bg="#151d34", highlightbackground=COLORS["line"], highlightthickness=1)
        badge.pack(side="left", padx=6)
        tk.Label(badge, text="6 BOT  •  TEK MERKEZ", bg="#151d34", fg=COLORS["violet"], font=("Consolas", 9, "bold")).pack(padx=14, pady=10)
        self.book = ttk.Notebook(self, style="Vip.TNotebook")
        self.book.pack(fill="both", expand=True)
        self.tabs = {}
        for spec in APPS:
            tab = BotTab(self.book, self, spec)
            self.tabs[spec.key] = tab
            self.book.add(tab, text=f" {spec.icon} {spec.title} ")
        self.book.bind("<<NotebookTabChanged>>", lambda _event: self.after(100, self.refresh_current))
        footer = tk.Frame(self, bg="#080e1d", height=34)
        footer.pack(fill="x")
        self.log_var = tk.StringVar(value="Nexus VIP hazır · bot alanları birbirinden izole")
        tk.Label(footer, textvariable=self.log_var, bg="#080e1d", fg=COLORS["muted"], font=("Consolas", 9)).pack(side="left", padx=18, pady=8)

    def button(self, parent, text, command, kind="ghost"):
        palette = {"ghost": ("#17233d", COLORS["text"]), "cyan": ("#087e91", "white"), "violet": ("#6847ba", "white"), "danger": ("#8d2942", "white")}
        bg, fg = palette[kind]
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=COLORS["cyan"], activeforeground="#02050b", relief="flat", bd=0, padx=11, pady=7, cursor="hand2", font=("Segoe UI Semibold", 9))

    def run_job(self, job, finished):
        def worker():
            error = None
            try:
                job()
            except Exception as exc:
                error = exc
            self.after(0, lambda: self._finish(error, finished))
        threading.Thread(target=worker, daemon=True).start()

    def _finish(self, error, finished):
        finished(error)
        if error:
            self.log("HATA · " + str(error))
            messagebox.showerror("Nexus VIP", str(error), parent=self)

    def current_tab(self):
        selected = self.book.select()
        return self.nametowidget(selected) if selected else None

    def refresh_current(self):
        tab = self.current_tab()
        if isinstance(tab, BotTab):
            tab.refresh()

    def log(self, text):
        self.after(0, lambda: self.log_var.set(time.strftime("%H:%M:%S") + "  " + text))

    def save_settings(self):
        bots = {key: {"path": tab.path_var.get().strip()} for key, tab in self.tabs.items()}
        self.settings = {"server_url": self.server_url.get().strip().rstrip("/"), "admin_token": self.admin_token.get().strip(), "bots": bots}
        write_json(SETTINGS_FILE, self.settings)
        self.log("Panel ayarları kaydedildi")

    def _pulse(self):
        phase = int(time.time() * 3) % 3
        self.led.configure(fg=(COLORS["cyan"], "#4b87a1", COLORS["violet"])[phase])
        self.after(260, self._pulse)

    def close(self):
        self.save_settings()
        self.destroy()


if __name__ == "__main__":
    VipPanel().mainloop()
