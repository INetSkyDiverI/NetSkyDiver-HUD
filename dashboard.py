#!/usr/bin/env python3
"""Glass desktop dashboard for XFCE, displaying local weather and RSS news."""
APP_VERSION = '1.0.0'
import datetime as dt
import fcntl
import json
import math
import shutil
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
import threading
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET

from collections import deque
import cairo
import psutil
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_foreign('cairo')
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

CONFIG = Path.home() / '.config/netskydiver-dashboard/settings.json'
CACHE = Path.home() / '.cache/netskydiver-dashboard'
ICONS = Path('/usr/share/xfce4/weather/icons/liquid/128')
SCALE = .55
HUD_WIDTH, HUD_HEIGHT = round(1672*SCALE), round(941*SCALE)
NEWS_PANEL = (1055, 498, 538, 290)
FORECAST_PANEL = (1055, 170, 538, 310)
NEWS_ACCENT = (1.0, .40, .65)
NEWS_ACCENT_GLOW = (1.0, .55, .78)
FORECAST_ACCENT = (.35, .78, 1.0)
FORECAST_ACCENT_GLOW = (.50, .88, 1.0)
# Panel border colors - each panel different
PANEL_HEALTH = (.30, .95, .85)      # Teal/Cyan
PANEL_MAIN = (.65, .50, 1.0)        # Viola
PANEL_NET = (.25, .95, .60)         # Verde
PANEL_ARC = (1.0, .72, .35)         # Amber/Oro
# News badge colors - each news different
NEWS_COLORS = [
    (.75, .45, 1.0),    # Viola
    (.30, .95, .65),    # Verde
    (1.0, .60, .30),    # Arancione
    (1.0, .45, .70),    # Rosa/Magenta
]
# CPU dynamic colors
CPU_COLOR_LOW = (.18, .90, .63)       # Verde brillante
CPU_COLOR_MID = (1.0, .80, .25)       # Giallo/Oro
CPU_COLOR_HIGH = (1.0, .55, .25)      # Arancione
CPU_COLOR_CRITICAL = (1.0, .25, .35)  # Rosso
# Network colors - TX rosso, RX verde
NET_TX_COLOR = (1.0, .30, .35)        # Rosso per upload
NET_RX_COLOR = (.20, .95, .55)        # Verde per download
DAYS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato', 'Domenica']
MONTHS = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']
DEFAULTS = {'city': 'Terracina', 'latitude': 41.2873, 'longitude': 13.2360,
            'rss': 'https://www.ansa.it/sito/notizie/topnews/topnews_rss.xml',
            'news_source': 'ANSA', 'refresh_minutes': 10}

CSS = b'''
#netsky-window, #netsky-dial, #netsky-shell { background-color: transparent; background-image: none; }
#netsky-shell label { color: #eef6ff; font-family: "NetSkyDiver Mono", monospace; text-shadow: 0 1px 3px #020a10; }
#netsky-shell button { background-color: rgba(15,48,68,0.35); background-image: linear-gradient(to bottom, rgba(173,218,245,0.48), rgba(90,145,190,0.35) 48%, rgba(21,45,72,0.52) 50%, rgba(12,30,52,0.65)); border: 1px solid rgba(125,220,255,0.42); box-shadow: inset 0 1px 0 rgba(230,255,255,0.35), 0 2px 8px rgba(0,0,0,0.3); padding: 3px 5px; border-radius: 6px; min-height: 0; color: #d8f4ff; }
#netsky-shell button:hover { background-color: rgba(80,180,230,0.62); border-color: #b0f4ff; box-shadow: inset 0 1px 0 rgba(255,255,255,0.4), 0 0 15px rgba(100,220,255,0.35); }
#netsky-shell button.news-item { min-height: 0; padding: 7px 13px; background-color: rgba(8,22,38,0.92); border-radius: 8px; }
#netsky-shell button.news-0 { background-image: linear-gradient(135deg, rgba(160,100,255,0.32) 0%, rgba(90,55,190,0.22) 38%, rgba(40,25,90,0.82) 50%, rgba(18,10,46,0.94) 100%); border: 1px solid rgba(170,110,255,0.55); border-left: 5px solid #a060ff; box-shadow: 0 4px 20px rgba(130,85,230,0.35), inset 0 1px 0 rgba(190,150,255,0.30), inset 0 -1px 0 rgba(80,40,180,0.20); }
#netsky-shell button.news-0:hover { background-image: linear-gradient(135deg, rgba(200,140,255,0.46) 0%, rgba(120,80,210,0.34) 38%, rgba(65,42,128,0.88) 50%); border-color: #c8a0ff; border-left-color: #c090ff; box-shadow: 0 0 28px rgba(170,110,255,0.65), inset 0 1px 0 rgba(220,190,255,0.35); }
#netsky-shell button.news-1 { background-image: linear-gradient(135deg, rgba(80,245,165,0.32) 0%, rgba(45,185,105,0.22) 38%, rgba(20,92,52,0.82) 50%, rgba(8,46,28,0.94) 100%); border: 1px solid rgba(90,255,175,0.55); border-left: 5px solid #50f0a0; box-shadow: 0 4px 20px rgba(65,225,145,0.35), inset 0 1px 0 rgba(150,255,205,0.30), inset 0 -1px 0 rgba(30,160,80,0.20); }
#netsky-shell button.news-1:hover { background-image: linear-gradient(135deg, rgba(115,255,185,0.46) 0%, rgba(70,210,125,0.34) 38%, rgba(32,124,72,0.88) 50%); border-color: #96ffc8; border-left-color: #80ffc0; box-shadow: 0 0 28px rgba(90,255,165,0.65), inset 0 1px 0 rgba(190,255,220,0.35); }
#netsky-shell button.news-2 { background-image: linear-gradient(135deg, rgba(255,155,82,0.32) 0%, rgba(205,105,52,0.22) 38%, rgba(122,62,30,0.82) 50%, rgba(68,34,16,0.94) 100%); border: 1px solid rgba(255,165,92,0.55); border-left: 5px solid #ff9050; box-shadow: 0 4px 20px rgba(255,145,72,0.35), inset 0 1px 0 rgba(255,205,162,0.30), inset 0 -1px 0 rgba(180,80,20,0.20); }
#netsky-shell button.news-2:hover { background-image: linear-gradient(135deg, rgba(255,185,115,0.46) 0%, rgba(225,135,72,0.34) 38%, rgba(154,82,40,0.88) 50%); border-color: #ffcc90; border-left-color: #ffb080; box-shadow: 0 0 28px rgba(255,165,92,0.65), inset 0 1px 0 rgba(255,220,180,0.35); }
#netsky-shell button.news-3 { background-image: linear-gradient(135deg, rgba(255,112,182,0.32) 0%, rgba(205,72,132,0.22) 38%, rgba(122,40,82,0.82) 50%, rgba(68,18,44,0.94) 100%); border: 1px solid rgba(255,135,192,0.55); border-left: 5px solid #ff70b0; box-shadow: 0 4px 20px rgba(255,105,172,0.35), inset 0 1px 0 rgba(255,185,222,0.30), inset 0 -1px 0 rgba(180,40,100,0.20); }
#netsky-shell button.news-3:hover { background-image: linear-gradient(135deg, rgba(255,145,202,0.46) 0%, rgba(225,105,162,0.34) 38%, rgba(154,62,102,0.88) 50%); border-color: #ffaad8; border-left-color: #ffa0d0; box-shadow: 0 0 28px rgba(255,135,192,0.65), inset 0 1px 0 rgba(255,210,235,0.35); }
#netsky-shell button.news-trigger { background-color: rgba(25,70,100,0.70); background-image: linear-gradient(to bottom, rgba(100,200,240,0.35), rgba(40,100,140,0.30) 48%, rgba(15,45,70,0.70) 50%); border: 1px solid #60c0e8; border-radius: 15px; padding: 4px 10px; box-shadow: 0 0 12px rgba(80,180,230,0.30); }
#netsky-shell button.news-trigger:hover { background-color: rgba(60,150,200,0.65); border-color: #a0e8ff; box-shadow: inset 0 1px 0 rgba(220,250,255,0.4), 0 0 25px rgba(100,200,255,0.50); }
#netsky-shell button.news-trigger label { font-family: "NetSkyDiver Mono", monospace; font-size: 11px; font-weight: bold; color: #e0f8ff; text-shadow: 0 0 8px rgba(100,200,255,0.5); }
#netsky-shell .headline { font-family: "NetSkyDiver Mono", monospace; font-size: 12px; color: #f2fbff; letter-spacing: 0.02em; }
#netsky-shell .news-time-0 { color: #c090ff; font-family: "NetSkyDiver Mono", monospace; font-size: 12px; font-weight: bold; text-shadow: 0 0 7px rgba(170,110,255,0.60); }
#netsky-shell .news-time-1 { color: #70f0b0; font-family: "NetSkyDiver Mono", monospace; font-size: 12px; font-weight: bold; text-shadow: 0 0 7px rgba(100,255,170,0.60); }
#netsky-shell .news-time-2 { color: #ffa060; font-family: "NetSkyDiver Mono", monospace; font-size: 12px; font-weight: bold; text-shadow: 0 0 7px rgba(255,165,90,0.60); }
#netsky-shell .news-time-3 { color: #ff90c0; font-family: "NetSkyDiver Mono", monospace; font-size: 12px; font-weight: bold; text-shadow: 0 0 7px rgba(255,145,200,0.60); }
#netsky-shell .news-num-0 { color: #9060d8; font-family: "NetSkyDiver Mono", monospace; font-size: 10px; font-weight: bold; text-shadow: 0 0 5px rgba(140,80,220,0.45); }
#netsky-shell .news-num-1 { color: #48c885; font-family: "NetSkyDiver Mono", monospace; font-size: 10px; font-weight: bold; text-shadow: 0 0 5px rgba(72,200,130,0.45); }
#netsky-shell .news-num-2 { color: #d87040; font-family: "NetSkyDiver Mono", monospace; font-size: 10px; font-weight: bold; text-shadow: 0 0 5px rgba(216,112,64,0.45); }
#netsky-shell .news-num-3 { color: #d86090; font-family: "NetSkyDiver Mono", monospace; font-size: 10px; font-weight: bold; text-shadow: 0 0 5px rgba(216,96,144,0.45); }
'''


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    temp.replace(path)


def download(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'NetSkyDiver-Dashboard/1.0 (desktop RSS reader)'})
    with urllib.request.urlopen(request, timeout=15) as result:
        return result.read(2_000_000)


def weather(settings):
    query = urllib.parse.urlencode({
        'latitude': settings['latitude'], 'longitude': settings['longitude'],
        'current': 'temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code,wind_speed_10m',
        'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max',
        'timezone': 'Europe/Rome', 'forecast_days': 3,
    })
    result = json.loads(download('https://api.open-meteo.com/v1/forecast?' + query))
    if 'current' not in result or 'daily' not in result:
        raise ValueError('Previsioni non disponibili')
    return result


def news(settings):
    root = ET.fromstring(download(settings['rss']))
    articles = []
    for item in root.findall('.//item')[:5]:
        title = item.findtext('title', '').strip()
        link = item.findtext('link', '').strip()
        if not title or urllib.parse.urlparse(link).scheme not in ('http', 'https'):
            continue
        articles.append({'title': title, 'link': link, 'date': item.findtext('pubDate', '')})
    if not articles:
        raise ValueError('Nessuna notizia disponibile')
    return articles


def condition(code, daylight=True):
    if code == 0:
        return 'Sereno', 'sun' if daylight else 'sun-night'
    if code == 1:
        return 'Poco nuvoloso', 'lightcloud' if daylight else 'lightcloud-night'
    if code == 2:
        return 'Parzialmente nuvoloso', 'partlycloud' if daylight else 'partlycloud-night'
    if code == 3:
        return 'Nuvoloso', 'cloud'
    if code in (45, 48):
        return 'Nebbia', 'fog'
    if code in (51, 53, 55, 56, 57):
        return 'Pioviggine', 'lightrain'
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return 'Pioggia', 'rain'
    if code in (71, 73, 75, 77, 85, 86):
        return 'Neve', 'snow'
    if code in (95, 96, 99):
        return 'Temporale', 'rainthunder'
    return 'Meteo non disponibile', 'nodata'


def label(text='', style=None, xalign=0):
    widget = Gtk.Label(label=text, xalign=xalign)
    if style:
        widget.get_style_context().add_class(style)
    return widget


def box(orientation=Gtk.Orientation.VERTICAL, spacing=0):
    return Gtk.Box(orientation=orientation, spacing=spacing)


def weather_icon(image, name, size):
    path = ICONS / f'{name}.png'
    if path.exists():
        image.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), size, size, True))
    else:
        image.set_from_icon_name('weather-overcast', Gtk.IconSize.DIALOG)
        image.set_pixel_size(size)


class Dashboard(Gtk.Window):
    def __init__(self):
        super().__init__(title='NetSkyDiver Desktop Dashboard')
        self.settings = {**DEFAULTS, **load_json(CONFIG, {})}
        if self.settings.get('layout') != 'horizontal-glass':
            if self.settings.get('layout') != 'horizontal-radar':
                self.settings.pop('position', None)
            self.settings['layout'] = 'horizontal-glass'
            save_json(CONFIG, self.settings)
        self.pending = set()
        self.results = {}
        self.errors = {}
        self.set_name('netsky-window')
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_keep_below(True)
        self.stick()
        screen = self.get_screen()
        if screen.is_composited() and screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.connect('destroy', Gtk.main_quit)
        self.build()
        self.show_all()
        self.place()
        GLib.idle_add(self.apply_input_shape)
        self.restore_cache()
        self.refresh()
        GLib.timeout_add_seconds(max(5, self.settings['refresh_minutes']) * 60, self.refresh)

    def build(self):
        shell = Gtk.Fixed()
        shell.set_name('netsky-shell')
        self.shell = shell
        shell.set_size_request(HUD_WIDTH, HUD_HEIGHT)
        self.add(shell)
        self.drag_origin = None
        self.current_weather = None
        self.weather_image = None
        self.forecast_data = []
        self.cpu = 0.0
        self.cpu_temperature = None
        self.cpu_temp_limit = None
        self.cpu_frequency = None
        self.boot_time = psutil.boot_time()
        self.per_cpu = [0.0] * (psutil.cpu_count(logical=True) or 1)
        self.memory = psutil.virtual_memory()
        self.disk = shutil.disk_usage(Path.home())
        self.network = (0.0, 0.0)
        self.net_history = deque(maxlen=60)
        self.net_scale = 8192
        self.net_device = '—'
        self.net_capacity = 0
        self.previous_net = None
        psutil.cpu_percent(interval=None)
        psutil.cpu_percent(interval=None, percpu=True)
        dial = Gtk.EventBox()
        dial.set_visible_window(False)
        dial.set_tooltip_text('Trascina per spostare i moduli HUD')
        dial.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        dial.connect('button-press-event', self.start_drag)
        dial.connect('motion-notify-event', self.move_drag)
        dial.connect('button-release-event', self.end_drag)
        self.dial = Gtk.DrawingArea()
        self.dial.set_name('netsky-dial')
        self.dial.set_size_request(HUD_WIDTH, HUD_HEIGHT)
        self.dial.connect('draw', self.draw_dial)
        self.dial.set_tooltip_text('Trascina per spostare tutto l’HUD; clicca sul titolo NEWS per richiudere le notizie')
        self.dial.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        self.dial.connect('button-press-event', self.start_drag)
        self.dial.connect('motion-notify-event', self.move_drag)
        self.dial.connect('button-release-event', self.end_drag)
        self.dial.connect('realize', self.set_move_cursor)
        dial.add(self.dial)
        shell.put(dial, 0, 0)
        GLib.timeout_add(500, self.animate_dial)
        self.sample_system()
        GLib.timeout_add_seconds(2, self.sample_system)

        self.news_slots = []
        self.news_revealed = True
        self.news_hover_armed = False
        self._news_positions = {}
        self._news_anim_x = {}
        self._news_raised = None
        self.article_urls = {}
        for index in range(3):
            button = Gtk.Button()
            button.set_size_request(round(486*SCALE), round(44*SCALE))
            button.get_style_context().add_class('news-item')
            button.get_style_context().add_class(f'news-{index}')
            row = box(Gtk.Orientation.HORIZONTAL, 8)
            num = label(f'0{index+1}', f'news-num-{index}')
            num.set_size_request(20, -1)
            timestamp = label('—', f'news-time-{index}')
            timestamp.set_size_request(52, -1)
            headline = label('Caricamento…', 'headline')
            headline.set_line_wrap(True)
            headline.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            headline.set_max_width_chars(37)
            headline.set_lines(2)
            headline.set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(num, False, False, 0)
            row.pack_start(timestamp, False, False, 0)
            row.pack_start(headline, True, True, 0)
            button.add(row)
            button.set_sensitive(False)
            button.connect('clicked', self.open_article)
            ox, oy = round(1088*SCALE), round((572+50*index)*SCALE)
            shell.put(button, ox, oy)
            self._news_positions[button] = (ox, oy)
            self.news_slots.append((button, timestamp, headline))
        GLib.timeout_add(60, self._poll_news_hover)
        self.control_buttons = []
        for icon, tooltip, callback, x in (
            ('view-refresh-symbolic', 'Aggiorna meteo e notizie', self.refresh, 1480),
            ('window-close-symbolic', 'Chiudi HUD', self.destroy, 1530),
        ):
            button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            button.set_tooltip_text(tooltip)
            button.connect('clicked', lambda _, action=callback: action())
            shell.put(button, round(x*SCALE), round(800*SCALE))
            self.control_buttons.append(button)

    def open_article(self, button):
        url = self.article_urls.get(button)
        if url:
            webbrowser.open(url)

    def apply_input_shape(self):
        window = self.get_window()
        if window is None:
            return False
        region = cairo.Region()
        hit_surface = cairo.ImageSurface(cairo.FORMAT_A8, HUD_WIDTH, HUD_HEIGHT)
        context = cairo.Context(hit_surface)
        context.scale(SCALE, SCALE)
        self.outline(context)
        context.set_source_rgba(1, 1, 1, 1)
        context.fill()
        hit_surface.flush()
        pixels = memoryview(hit_surface.get_data()).cast('B')
        stride = hit_surface.get_stride()
        for y in range(HUD_HEIGHT):
            start = None
            for x in range(HUD_WIDTH+1):
                inside = x < HUD_WIDTH and pixels[y*stride+x] > 128
                if inside and start is None:
                    start = x
                elif not inside and start is not None:
                    region.union(cairo.RectangleInt(start, y, x-start, 1))
                    start = None
        window.input_shape_combine_region(region, 0, 0)
        return False

    def animate_dial(self):
        if not self.news_revealed and not self.drag_origin:
            pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
            _, root_x, root_y = pointer.get_position()
            window_x, window_y = self.get_position()
            x, y = (root_x-window_x)/SCALE, (root_y-window_y)/SCALE
            left, top, width, height = NEWS_PANEL
            inside = left <= x <= left+width and top <= y <= top+height
            if not inside:
                self.news_hover_armed = True
            elif self.news_hover_armed:
                self.set_news_visible(True)
        self.dial.queue_draw()
        return True

    def set_news_visible(self, visible):
        self.news_revealed = visible
        self.news_hover_armed = False
        for button, _, _ in self.news_slots:
            button.set_visible(visible)
        self.dial.queue_draw()

    def _poll_news_hover(self):
        pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
        _, root_x, root_y = pointer.get_position()
        wx, wy = self.get_position()
        px, py = root_x - wx, root_y - wy

        hovered = None
        if self.news_revealed:
            for button, _, _ in self.news_slots:
                alloc = button.get_allocation()
                if alloc.x <= px <= alloc.x + alloc.width and alloc.y <= py <= alloc.y + alloc.height:
                    hovered = button
                    break

        # Z-order raise: re-stack tutti i widget quando cambia la card hovvata
        if hovered is not self._news_raised:
            self._news_raised = hovered
            for b, _, _ in self.news_slots:
                if b is not hovered:
                    ox, oy = self._news_positions[b]
                    cx = round(self._news_anim_x.get(b, ox))
                    self.shell.remove(b)
                    self.shell.put(b, cx, oy)
                    b.show_all()
            if hovered is not None:
                ox, oy = self._news_positions[hovered]
                cx = round(self._news_anim_x.get(hovered, ox))
                self.shell.remove(hovered)
                self.shell.put(hovered, cx, oy)
                hovered.show_all()

        # Animazione fluida verso target x (easing esponenziale)
        for button, _, _ in self.news_slots:
            ox, oy = self._news_positions[button]
            target = ox - round(7*SCALE) if button is hovered else ox
            cur = self._news_anim_x.get(button, float(ox))
            diff = target - cur
            if abs(diff) > 0.4:
                cur += diff * 0.35
                self._news_anim_x[button] = cur
                self.shell.move(button, round(cur), oy)
            elif round(cur) != target:
                self._news_anim_x[button] = float(target)
                self.shell.move(button, target, oy)
        return True

    @staticmethod
    def read_cpu_temperature():
        try:
            sensors = psutil.sensors_temperatures()
        except (AttributeError, OSError, NotImplementedError):
            return None, None
        readings = [
            reading for chip, entries in sensors.items() for reading in entries
            if (chip in ('coretemp', 'k10temp', 'k8temp', 'zenpower', 'cpu_thermal', 'cpu-thermal')
                or 'cpu' in reading.label.lower() or 'package' in reading.label.lower())
            and reading.current is not None and math.isfinite(reading.current) and reading.current > 0
        ]
        if not readings:
            return None, None
        hottest = max(readings, key=lambda reading: reading.current)
        limit = hottest.high if hottest.high and hottest.high > 0 else hottest.critical
        return hottest.current, limit if limit and limit > 0 else None

    def sample_system(self):
        self.cpu = psutil.cpu_percent(interval=None)
        self.per_cpu = psutil.cpu_percent(interval=None, percpu=True)
        self.cpu_temperature, self.cpu_temp_limit = self.read_cpu_temperature()
        try:
            frequency = psutil.cpu_freq()
            self.cpu_frequency = frequency.current if frequency and frequency.current > 0 else None
        except (OSError, NotImplementedError):
            self.cpu_frequency = None
        self.memory = psutil.virtual_memory()
        self.disk = shutil.disk_usage(Path.home())
        counters = psutil.net_io_counters(pernic=True)
        interfaces = psutil.net_if_stats()
        default_interface = None
        try:
            routes = Path('/proc/net/route').read_text().splitlines()[1:]
            defaults = [line.split() for line in routes if len(line.split()) >= 8 and line.split()[1] == '00000000']
            if defaults:
                default_interface = min(defaults, key=lambda route: int(route[6]))[0]
        except (OSError, ValueError):
            pass
        if default_interface not in counters:
            active = [name for name, stats in interfaces.items() if name != 'lo' and stats.isup and name in counters]
            default_interface = max(active, key=lambda name: counters[name].bytes_recv + counters[name].bytes_sent, default=None)
        now = time.monotonic()
        if default_interface:
            counter = counters[default_interface]
            if self.net_device != default_interface:
                self.net_history.clear()
            self.net_device = default_interface
            speed = interfaces[default_interface].speed if default_interface in interfaces else 0
            self.net_capacity = max(0, speed) * 1_000_000 / 8
            if self.previous_net and self.previous_net[0] == default_interface:
                _, recv, sent, previous_time = self.previous_net
                elapsed = max(now - previous_time, .01)
                self.network = (max(0, counter.bytes_recv - recv) / elapsed, max(0, counter.bytes_sent - sent) / elapsed)
            else:
                self.network = (0, 0)
            self.previous_net = (default_interface, counter.bytes_recv, counter.bytes_sent, now)
        else:
            self.net_device = 'OFFLINE'
            self.network = (0, 0)
            self.net_capacity = 0
            self.previous_net = None
            self.net_history.clear()
        self.net_history.append(self.network)
        peak = max((max(sample) for sample in self.net_history), default=0)
        self.net_scale = max(8192, 2 ** math.ceil(math.log2(max(1, peak))))
        return True

    @staticmethod
    def text(cr, value, x, y, size, color, bold=False, family='NetSkyDiver Mono', align='center'):
        cr.select_font_face(family, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(size)
        ext = cr.text_extents(str(value))
        offset = ext.width/2 if align == 'center' else (ext.width if align == 'right' else 0)
        left = x - ext.x_bearing - offset
        for dx, dy, alpha in ((2, 2, .80), (1, 1, .95)):
            cr.set_source_rgba(0, 0, 0, alpha)
            cr.move_to(left+dx, y+dy)
            cr.show_text(str(value))
        cr.set_source_rgba(*color)
        cr.move_to(left, y)
        cr.show_text(str(value))

    @staticmethod
    def rate(value):
        if value >= 1_048_576:
            return f'{value/1_048_576:.1f} MiB/s' if value < 104_857_600 else f'{value/1_048_576:.0f} MiB/s'
        if value >= 1024:
            return f'{value/1024:.1f} KiB/s' if value < 102400 else f'{value/1024:.0f} KiB/s'
        return f'{round(value)} B/s'

    @staticmethod
    def outline(cr):
        cr.new_path()
        cr.move_to(650, 54)
        cr.curve_to(658, 54, 663, 42, 680, 42)
        cr.line_to(936, 42)
        cr.curve_to(951, 42, 958, 50, 968, 61)
        cr.line_to(995, 88)
        cr.line_to(995, 183)
        cr.curve_to(995, 203, 1008, 211, 1030, 211)
        cr.line_to(1090, 158)
        cr.curve_to(1098, 151, 1104, 150, 1120, 150)
        cr.line_to(1545, 150)
        cr.curve_to(1563, 150, 1571, 158, 1582, 170)
        cr.line_to(1606, 201)
        cr.curve_to(1617, 214, 1617, 225, 1617, 244)
        cr.line_to(1617, 754)
        cr.curve_to(1617, 777, 1587, 806, 1550, 806)
        cr.line_to(1030, 806)
        cr.curve_to(990, 806, 975, 857, 933, 870)
        cr.line_to(398, 870)
        cr.curve_to(223, 870, 61, 686, 61, 502)
        cr.curve_to(61, 259, 287, 43, 560, 43)
        cr.curve_to(610, 43, 630, 50, 650, 54)
        cr.close_path()

    @staticmethod
    def bevel(cr, x, y, width, height, cut=28):
        corners = (
            (x+cut, y), (x+width-cut, y), (x+width, y+cut),
            (x+width, y+height-cut), (x+width-cut, y+height),
            (x+cut, y+height), (x, y+height-cut), (x, y+cut),
        )
        # Round the transitions between the straight and diagonal edges.
        def toward(start, end):
            distance = math.hypot(end[0]-start[0], end[1]-start[1])
            ratio = min(7/distance, .35) if distance else 0
            return tuple(a+(b-a)*ratio for a, b in zip(start, end))
        cr.new_path()
        for index, corner in enumerate(corners):
            before = toward(corner, corners[index-1])
            after = toward(corner, corners[(index+1)%len(corners)])
            if index == 0:
                cr.move_to(*before)
            else:
                cr.line_to(*before)
            cr.curve_to(*corner, *corner, *after)
        cr.close_path()

    @staticmethod
    def glow(cr, color):
        cr.save()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        # Enhanced glass glow with softer outer edge
        for width, opacity in ((10, .025), (6, .055), (3.5, .22), (2, .55), (1.2, .88)):
            cr.set_line_width(width)
            cr.set_source_rgba(*color, opacity)
            cr.stroke_preserve()
        cr.restore()
        cr.new_path()

    def panel(self, cr, x, y, width, height, color):
        self.bevel(cr, x, y, width, height)
        cr.set_line_width(1.5)
        cr.set_source_rgba(*color, .60)
        cr.stroke()

    @staticmethod
    def line(cr, x1, y1, x2, y2, color, width=1):
        cr.move_to(x1, y1)
        cr.line_to(x2, y2)
        cr.set_source_rgba(*color)
        cr.set_line_width(width)
        cr.stroke()

    @staticmethod
    def cpu_color(fraction):
        """Restituisce colore dinamico basato sull'utilizzo CPU"""
        if fraction < 0.30:
            return CPU_COLOR_LOW
        elif fraction < 0.60:
            # Interpolazione verde -> giallo
            t = (fraction - 0.30) / 0.30
            return tuple(CPU_COLOR_LOW[i] + (CPU_COLOR_MID[i] - CPU_COLOR_LOW[i]) * t for i in range(3))
        elif fraction < 0.85:
            # Interpolazione giallo -> arancione
            t = (fraction - 0.60) / 0.25
            return tuple(CPU_COLOR_MID[i] + (CPU_COLOR_HIGH[i] - CPU_COLOR_MID[i]) * t for i in range(3))
        else:
            # Interpolazione arancione -> rosso
            t = (fraction - 0.85) / 0.15
            return tuple(CPU_COLOR_HIGH[i] + (CPU_COLOR_CRITICAL[i] - CPU_COLOR_HIGH[i]) * min(1, t) for i in range(3))

    def bar(self, cr, x, y, width, fraction, color, dynamic_cpu=False):
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        actual_color = self.cpu_color(fraction) if dynamic_cpu else color
        # Background bar
        self.line(cr, x, y, x+width, y, (*color, .18), 15)
        # Filled portion with gradient effect
        fill_width = width * max(0, min(1, fraction))
        if fill_width > 2:
            # Gradient fill for CPU bars
            if dynamic_cpu:
                gradient = cairo.LinearGradient(x, 0, x + fill_width, 0)
                gradient.add_color_stop_rgba(0, *self.cpu_color(0), 0.95)
                gradient.add_color_stop_rgba(0.5, *self.cpu_color(fraction * 0.5), 0.95)
                gradient.add_color_stop_rgba(1, *actual_color, 1)
                cr.move_to(x, y)
                cr.line_to(x + fill_width, y)
                cr.set_line_width(14)
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                cr.set_source(gradient)
                cr.stroke()
            else:
                self.line(cr, x, y, x+fill_width, y, (*actual_color, 1), 14)
            # Glow effect for high usage
            if dynamic_cpu and fraction > 0.75:
                glow_intensity = (fraction - 0.75) / 0.25 * 0.4
                cr.move_to(x, y)
                cr.line_to(x + fill_width, y)
                cr.set_line_width(20)
                cr.set_source_rgba(*actual_color, glow_intensity)
                cr.stroke()
        cr.set_line_cap(cairo.LINE_CAP_BUTT)

    def outer_gauge(self, cr, cyan, teal, amber):
        cr.save()
        cr.translate(493, 484)
        for radius, color, width in ((410, cyan, 2.5), (398, cyan, 1.3), (366, amber, 1.5)):
            cr.new_path()
            cr.arc(0, 0, radius, math.radians(119), math.radians(292))
            cr.set_source_rgba(*color, .7)
            cr.set_line_width(width)
            cr.stroke()
        for angle in (119, 176, 234, 292):
            radians = math.radians(angle)
            self.line(cr, 366*math.cos(radians), 366*math.sin(radians),
                      410*math.cos(radians), 410*math.sin(radians), (*cyan, .58), 1.5)
        groups = ((119, 176, self.disk.free/max(1, self.disk.total), amber),
                  (176, 234, self.memory.percent/100, teal),
                  (234, 292, self.cpu/100, cyan))
        for start, end, value, color in groups:
            for i in range(22):
                angle = start+(end-start)*i/22
                cr.new_path()
                cr.arc(0, 0, 382, math.radians(angle+.3), math.radians(angle+(end-start)/22-.4))
                cr.set_line_width(22)
                cr.set_source_rgba(*color, .97 if (i+.5)/22 <= value else .16)
                cr.stroke()
        cr.restore()

    def system_health(self, cr, cyan, teal, amber, pale, dim):
        self.panel(cr, 665, 58, 315, 215, cyan)
        self.text(cr, 'SYSTEM HEALTH', 822, 94, 21, pale, True)
        self.line(cr, 688, 106, 957, 106, (*cyan, .85))
        temperature = self.cpu_temperature
        limit = self.cpu_temp_limit
        color = amber if temperature is not None and limit is not None and temperature >= limit else teal
        self.text(cr, 'CPU TEMP', 691, 130, 16, dim, True, align='left')
        value = f'{temperature:.1f}°C' if temperature is not None else 'N/D'
        self.text(cr, value, 951, 132, 25, (*color, 1), True, align='right')
        if temperature is not None and limit is not None:
            self.bar(cr, 696, 146, 252, temperature/limit, color)
        else:
            self.line(cr, 691, 147, 952, 147, (*cyan, .65))
        self.text(cr, 'CPU FREQ', 691, 177, 16, dim, True, align='left')
        frequency = f'{self.cpu_frequency/1000:.2f} GHz' if self.cpu_frequency is not None else 'N/D'
        self.text(cr, frequency, 951, 177, 21, (*cyan, 1), True, align='right')
        self.line(cr, 691, 191, 952, 191, (*cyan, .70))
        uptime = max(0, int(time.time()-self.boot_time))
        days, remainder = divmod(uptime, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes = remainder//60
        uptime_text = f'{days}g {hours:02d}h {minutes:02d}m' if days else f'{hours:02d}h {minutes:02d}m'
        self.text(cr, 'UPTIME', 691, 224, 16, dim, True, align='left')
        self.text(cr, uptime_text, 951, 224, 21, pale, True, align='right')
        self.text(cr, '● LIVE', 951, 252, 13, (*teal, 1), True, align='right')

    def network_graph(self, cr, cyan, teal, amber):
        x, y, w, h = 574, 604, 426, 69
        for index in range(11):
            self.line(cr, x+index*w/10, y, x+index*w/10, y+h, (*cyan, .10))
        for index in range(5):
            self.line(cr, x, y+index*h/4, x+w, y+index*h/4, (*cyan, .13))
        history = list(self.net_history)
        if history:
            for direction, sign, color in ((0, -1, NET_RX_COLOR), (1, 1, NET_TX_COLOR)):
                cr.new_path()
                for index, sample in enumerate(history):
                    value = sample[direction]
                    xx = x+w-(len(history)-1-index)*w/59
                    yy = y+h/2+sign*min(1, value/self.net_scale)*h/2
                    if index == 0:
                        cr.move_to(xx, yy)
                    else:
                        cr.line_to(xx, yy)
                cr.set_source_rgba(*color, .90)
                cr.set_line_width(2.5)
                cr.stroke()
                # Glow effect for network lines
                cr.new_path()
                for index, sample in enumerate(history):
                    value = sample[direction]
                    xx = x+w-(len(history)-1-index)*w/59
                    yy = y+h/2+sign*min(1, value/self.net_scale)*h/2
                    if index == 0:
                        cr.move_to(xx, yy)
                    else:
                        cr.line_to(xx, yy)
                cr.set_source_rgba(*color, .25)
                cr.set_line_width(5)
                cr.stroke()
        self.line(cr, x, y+h/2, x+w, y+h/2, (*teal, .45))
        for index in range(22):
            lit = (index+.5)/22 <= min(1, max(self.network)/self.net_scale)
            cr.new_path()
            xx = 411+index*17
            cr.move_to(xx+6, 758)
            cr.line_to(xx+20, 758)
            cr.line_to(xx+14, 778)
            cr.line_to(xx, 778)
            cr.close_path()
            cr.set_source_rgba(*amber, 1 if lit else .16)
            cr.fill()

    def draw_dial(self, area, cr):
        cyan = (.36, .88, 1)
        teal = (.35, 1, .77)
        amber = (1, .72, .35)
        violet = (.68, .69, 1)
        pale = (1, 1, 1, 1)
        dim = (.88, .96, 1, 1)
        cr.save()
        cr.scale(SCALE, SCALE)
        cr.save()
        self.outline(cr)
        cr.clip()
        self.outer_gauge(cr, cyan, teal, amber)
        cr.restore()
        self.system_health(cr, PANEL_HEALTH, teal, amber, pale, dim)
        self.panel(cr, 374, 292, 660, 270, PANEL_MAIN)       # Main panel - Viola
        self.panel(cr, 374, 581, 660, 110, PANEL_NET)        # Net I/O - Verde
        self.panel(cr, 351, 704, 683, 104, PANEL_ARC)        # Arc scale - Amber
        self.panel(cr, *FORECAST_PANEL, FORECAST_ACCENT)
        self.panel(cr, *NEWS_PANEL, NEWS_ACCENT)
        # CPU with dynamic color
        cpu_frac = self.cpu/100
        cpu_dyn_color = self.cpu_color(cpu_frac)
        self.text(cr, 'CPU LOAD', 271, 300, 21, pale, True)
        self.text(cr, f'{self.cpu:.0f}%', 271, 347, 42, (*cpu_dyn_color, 1), True)
        self.bar(cr, 206, 373, 132, cpu_frac, cyan, dynamic_cpu=True)
        self.text(cr, f'{len(self.per_cpu)} LOGICAL CPU', 271, 400, 13, dim)
        # RAM and DISK with standard colors
        for top, title, value, fraction, color, detail in (
            (445, 'RAM USAGE', f'{self.memory.percent:.0f}%', self.memory.percent/100, teal, f'{(self.memory.total-self.memory.available)/2**30:.1f} / {self.memory.total/2**30:.1f} GiB'),
            (590, 'DISK FREE', f'{self.disk.free/2**30:.0f} GiB', self.disk.free/max(1, self.disk.total), amber, f'{100*self.disk.free/max(1, self.disk.total):.0f}% FREE'),
        ):
            self.text(cr, title, 271, top, 21, pale, True)
            self.text(cr, value, 271, top+47, 42, (*color, 1), True)
            self.bar(cr, 206, top+73, 132, fraction, color)
            self.text(cr, detail, 271, top+100, 13, dim)
        for y in (414, 559):
            self.line(cr, 193, y, 349, y, (*cyan, .70), 1.5)
        # Per-core meters as semicircles - improved layout
        num_cores = len(self.per_cpu)
        # Title for CPU cores section
        self.text(cr, 'CPU CORES', 480, 160, 14, (*PANEL_MAIN, .95), bold=True, align='center')
        self.line(cr, 390, 170, 570, 170, (*PANEL_MAIN, .80), 1.5)

        # Calculate optimal grid layout
        if num_cores <= 4:
            cols = num_cores
        elif num_cores <= 8:
            cols = 4
        elif num_cores <= 12:
            cols = 6
        else:
            cols = 8
        rows = math.ceil(num_cores / cols)

        # Sizing
        radius = 20
        spacing_x = 55
        spacing_y = 58

        # Center the grid - spostato a sinistra
        grid_width = (cols - 1) * spacing_x
        start_x = 480 - grid_width // 2
        start_y = 205

        for index, load in enumerate(self.per_cpu):
            col = index % cols
            row = index // cols
            cx = start_x + col * spacing_x
            cy = start_y + row * spacing_y
            core_frac = load / 100
            core_color = self.cpu_color(core_frac)

            # Outer ring glow
            cr.new_path()
            cr.arc(cx, cy, radius + 2, math.pi, 2 * math.pi)
            cr.set_line_width(2)
            cr.set_source_rgba(*PANEL_MAIN, .15)
            cr.stroke()

            # Background arc (semicircle)
            cr.new_path()
            cr.arc(cx, cy, radius, math.pi, 2 * math.pi)
            cr.set_line_width(7)
            cr.set_source_rgba(*PANEL_MAIN, .12)
            cr.stroke()

            # Filled arc based on load
            if core_frac > 0.01:
                cr.new_path()
                end_angle = math.pi + math.pi * core_frac
                cr.arc(cx, cy, radius, math.pi, end_angle)
                cr.set_line_width(7)
                gradient = cairo.RadialGradient(cx, cy - 8, 2, cx, cy, radius + 8)
                gradient.add_color_stop_rgba(0, *core_color, 1)
                gradient.add_color_stop_rgba(1, *core_color, .55)
                cr.set_source(gradient)
                cr.stroke()

            # Glow for high usage
            if core_frac > 0.65:
                glow_alpha = (core_frac - 0.65) / 0.35 * 0.45
                cr.new_path()
                cr.arc(cx, cy, radius + 4, math.pi, math.pi + math.pi * core_frac)
                cr.set_line_width(12)
                cr.set_source_rgba(*core_color, glow_alpha)
                cr.stroke()

            # Percentage inside semicircle
            self.text(cr, f'{int(load)}', cx, cy - 2, 12, (*core_color, 1) if core_frac > 0.25 else dim, bold=True, align='center')
            # CPU core label below
            self.text(cr, f'C{index}', cx, cy + 16, 10, (*PANEL_MAIN, .80), align='center')
        self.text(cr, 'NETSKYDIVER HUD', 420, 337, 25, pale, True, align='left')
        connected = self.net_device != 'OFFLINE'
        self.text(cr, '● ONLINE  |  LINK ACTIVE' if connected else '● OFFLINE', 992, 337, 19, (*(teal if connected else amber), 1), True, align='right')
        self.line(cr, 413, 354, 997, 354, (*cyan, .80))
        self.line(cr, 781, 380, 781, 536, (*cyan, .9), 2)
        now = dt.datetime.now()
        self.text(cr, now.strftime('%H:%M'), 582, 453, 96, pale, True, 'NetSkyDiver Mono')
        self.text(cr, f'{DAYS[now.weekday()][:3].upper()} {now.day:02d} {MONTHS[now.month-1][:3].upper()}', 582, 495, 23, dim)
        self.text(cr, '● '+self.settings['city'].upper(), 582, 530, 23, (*cyan, 1), True)
        if self.current_weather:
            current = self.current_weather
            description, _ = condition(current['weather_code'], bool(current['is_day']))
            if self.weather_image:
                cr.save()
                cr.translate(865, 363)
                cr.scale(1.6, 1.6)
                Gdk.cairo_set_source_pixbuf(cr, self.weather_image, 0, 0)
                cr.paint()
                cr.restore()
            self.text(cr, f"{round(current['temperature_2m'])}°C", 901, 483, 48, pale, True)
            self.text(cr, description, 901, 516, 22, dim, True)
            self.text(cr, f"UMID {current['relative_humidity_2m']}%  VENTO {round(current['wind_speed_10m'])} km/h", 901, 540, 12, dim)
        else:
            self.text(cr, 'METEO IN ATTESA', 901, 478, 19, dim)
        self.text(cr, 'NET I/O', 411, 615, 24, pale, True, align='left')
        self.text(cr, f'● TX {self.rate(self.network[1])}', 411, 646, 18, (*NET_TX_COLOR, 1), align='left')
        self.text(cr, f'● RX {self.rate(self.network[0])}', 411, 675, 18, (*NET_RX_COLOR, 1), align='left')
        self.line(cr, 560, 602, 560, 675, (*cyan, .7))
        self.network_graph(cr, cyan, teal, amber)
        self.text(cr, 'ARC SCALE', 411, 739, 23, pale, True, align='left')
        self.text(cr, self.rate(self.net_scale), 995, 776, 22, pale, True, align='right')
        self.text(cr, 'FORECAST', 1115, 216, 26, (*FORECAST_ACCENT, 1), True, align='left')
        self.text(cr, '3 DAYS', 1550, 216, 18, (*FORECAST_ACCENT_GLOW, .80), True, align='right')
        forecast_row_colors = [
            (1.0, .78, .28),    # Ambra/oro  — oggi
            (.35, .90, 1.0),    # Azzurro    — domani
            (.78, .58, 1.0),    # Lavanda    — dopodomani
        ]
        for index, item in enumerate(self.forecast_data):
            top = 235+index*72
            rc = forecast_row_colors[index % len(forecast_row_colors)]
            self.line(cr, 1105, top, 1555, top, (*rc, .60))
            if item['icon']:
                cr.save()
                cr.translate(1115, top+10)
                cr.scale(1.5, 1.5)
                Gdk.cairo_set_source_pixbuf(cr, item['icon'], 0, 0)
                cr.paint()
                cr.restore()
            self.text(cr, item['day'], 1200, top+30, 22, (*rc, 1), True, align='left')
            self.text(cr, self.settings['city'].upper(), 1200, top+50, 15, (*rc, .55), align='left')
            self.text(cr, item['range'], 1550, top+29, 28, (1.0, .94, .78, 1), True, align='right')
            rain_alpha = .95 if item['rain'] >= 50 else .72
            self.text(cr, f"PIOGGIA {item['rain']}%", 1550, top+50, 13, (.42, .80, 1.0, rain_alpha), align='right')
        if not self.forecast_data:
            self.text(cr, 'IN ATTESA', 1326, 343, 22, dim)
        weather_status = self.results.get('weather', {}).get('updated', '—')[-5:]
        if 'weather' in self.errors:
            weather_status += ' OFFLINE'
        self.text(cr, 'OPEN-METEO  '+weather_status, 1115, 460, 11, (*FORECAST_ACCENT, .65), align='left')
        self.text(cr, 'NEWS FEED  /  '+self.settings['news_source'], 1095, 548, 23, pale, True, align='left')
        status = 'OFFLINE' if 'news' in self.errors else ('SYNC' if 'news' in self.pending else 'LIVE')
        self.text(cr, '● '+status, 1555, 548, 16, (*(amber if status == 'OFFLINE' else teal), 1), True, align='right')
        self.line(cr, 1090, 561, 1560, 561, (*NEWS_ACCENT, .85))
        if not self.news_revealed:
            self.text(cr, 'Passa sopra per aprire il modulo delle notizie', 1320, 660, 15, dim)
        self.text(cr, 'LAST SYNC  '+self.results.get('news', {}).get('updated', '—')[-5:], 1095, 765, 12, (*NEWS_ACCENT, 1), align='left')
        cr.restore()
        return False

    def place(self):
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        rect = monitor.get_workarea()
        width, height = self.get_size()
        x, y = self.settings.get('position', [rect.x + max(0, rect.width-width-28), rect.y+35])
        visible = any(
            geometry.x <= x and geometry.y <= y and
            x+width <= geometry.x+geometry.width and y+height <= geometry.y+geometry.height
            for geometry in (display.get_monitor(i).get_geometry() for i in range(display.get_n_monitors()))
        )
        if not visible:
            x, y = rect.x + max(0, rect.width-width-28), rect.y+35
        self.move(x, y)

    def set_move_cursor(self, widget):
        window = widget.get_window()
        if window is not None:
            cursor = Gdk.Cursor.new_from_name(Gdk.Display.get_default(), 'move')
            if cursor:
                window.set_cursor(cursor)

    def start_drag(self, _widget, event):
        if event.button == 1:
            x, y = self.get_position()
            local_x, local_y = event.x_root - x, event.y_root - y
            if 1090 <= local_x/SCALE <= 1560 and 510 <= local_y/SCALE <= 565:
                self.set_news_visible(not self.news_revealed)
                return True
            for widget in [slot[0] for slot in self.news_slots] + self.control_buttons:
                bounds = widget.get_allocation()
                if widget.get_visible() and widget.get_sensitive() and bounds.x <= local_x <= bounds.x+bounds.width and bounds.y <= local_y <= bounds.y+bounds.height:
                    widget.clicked()
                    return True
            self.drag_origin = (event.x_root, event.y_root, x, y)
            return True
        return False

    def move_drag(self, _widget, event):
        if self.drag_origin:
            ox, oy, x, y = self.drag_origin
            self.move(round(x + event.x_root - ox), round(y + event.y_root - oy))
            return True
        return False

    def end_drag(self, _widget, event):
        if self.drag_origin and event.button == 1:
            self.drag_origin = None
            self.settings['position'] = list(self.get_position())
            save_json(CONFIG, self.settings)
            return True
        return False

    def restore_cache(self):
        for key in ('weather', 'news'):
            data = load_json(CACHE / f'{key}.json', None)
            if data and 'data' in data:
                self.results[key] = data
                self.draw(key, data['data'])
        self.update_status()

    def refresh(self):
        for key, fetch in (('weather', weather), ('news', news)):
            if key in self.pending:
                continue
            self.pending.add(key)
            threading.Thread(target=self.worker, args=(key, fetch), daemon=True).start()
        self.update_status()
        return True

    def worker(self, key, fetch):
        try:
            data = fetch(self.settings)
            result = {'data': data, 'updated': dt.datetime.now().isoformat(timespec='minutes')}
            save_json(CACHE / f'{key}.json', result)
            GLib.idle_add(self.finish, key, result, None)
        except Exception as error:
            print(f'{key}: {error}', flush=True)
            GLib.idle_add(self.finish, key, None, str(error))

    def finish(self, key, result, error):
        self.pending.discard(key)
        if result:
            self.results[key] = result
            self.errors.pop(key, None)
            self.draw(key, result['data'])
        else:
            self.errors[key] = error
            if key not in self.results:
                if key == 'weather':
                    self.current_weather = None
                    self.dial.queue_draw()
                else:
                    for button, _, headline in self.news_slots:
                        button.set_sensitive(False)
                        headline.set_text('Notizie non disponibili')
        self.update_status()
        return False

    def draw(self, key, data):
        if key == 'weather':
            self.draw_weather(data)
        else:
            self.draw_news(data)

    def draw_weather(self, data):
        self.current_weather = data['current']
        _, icon = condition(self.current_weather['weather_code'], bool(self.current_weather['is_day']))
        icon_path = ICONS / f'{icon}.png'
        self.weather_image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon_path), 43, 43, True) if icon_path.exists() else None
        daily = data['daily']
        self.forecast_data = []
        for i in range(min(3, len(daily['time']))):
            date = dt.date.fromisoformat(daily['time'][i])
            name = 'OGGI' if i == 0 else DAYS[date.weekday()][:3].upper()
            path = ICONS / f"{condition(daily['weather_code'][i])[1]}.png"
            image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 30, 30, True) if path.exists() else None
            self.forecast_data.append({'day': name, 'icon': image,
                                       'range': f"{round(daily['temperature_2m_min'][i])}° / {round(daily['temperature_2m_max'][i])}°",
                                       'rain': daily['precipitation_probability_max'][i]})
        self.dial.queue_draw()

    def draw_news(self, articles):
        self.article_urls.clear()
        for index, (button, time_label, headline) in enumerate(self.news_slots):
            if index >= len(articles):
                button.set_sensitive(False)
                time_label.set_text('—')
                headline.set_text('Nessuna notizia')
                continue
            article = articles[index]
            try:
                timestamp = parsedate_to_datetime(article['date']).astimezone().strftime('%H:%M')
            except (TypeError, ValueError):
                timestamp = '›'
            time_label.set_text(timestamp)
            headline.set_text(article['title'])
            button.set_sensitive(True)
            self.article_urls[button] = article['link']
        self.dial.queue_draw()

    def update_status(self):
        self.dial.queue_draw()


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    lock = (CACHE / 'dashboard.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    Dashboard()
    Gtk.main()


if __name__ == '__main__':
    main()
