import ctypes
import json
import math
import os
import secrets
import struct
import sys
import tempfile
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
import wave

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageTk

try:
    import winsound
except ImportError:
    winsound = None


BG = '#11131b'
PANEL = '#191c27'
CARD = '#202431'
TXT = '#f3f5fb'
MUTED = '#9098aa'
ACCENT = '#9585b9'
OUTLINE = '#756a8b'

SCROLL_TRACK = '#252a38'
SCROLL_THUMB = '#555d73'
SCROLL_THUMB_HOVER = '#777f9b'

PALETTE = ['#79699d', '#21a6a0', '#f39b45', '#e45c78', '#4978e8', '#ca9d35', '#37a977', '#d870a9']

TEXT = {
    "en": {
        "list_title": "YOUR LIST",
        "count": "{n} options on the wheel",
        "dedupe": "Remove duplicates",
        "clear": "Clear",
        "remove_picked": "Remove picked option",
        "restore_picked": "Restore removed",
        "tick_sound": "Tick sound",
        "spin": "SPIN",
        "add_option": "Add another option",
        "result_placeholder": "The result will appear here",
        "history": "HISTORY",
        "restore_hint": "Click to restore list",
        "current_list": "CURRENT LIST",
        "list_stamp": "LIST · {stamp}",
        "old_version": "OLDER VERSION",
        "need_two": "Add at least two\noptions",
        "need_options": "Add options",
        "spinning": "Spinning…",
        "first_hint_title": "YOUR LAST 50 LISTS",
        "first_hint_hover": "Hover a mark to preview a list",
        "first_hint_click": "Click to restore selected list",
    },
    "ru": {
        "list_title": "ВАШ СПИСОК",
        "count": "{n} вариантов в колесе",
        "dedupe": "Убрать повторы",
        "clear": "Очистить",
        "remove_picked": "Убирать выпавший вариант",
        "restore_picked": "Вернуть выпавшие",
        "tick_sound": "Звук щелчков",
        "spin": "КРУТИТЬ",
        "add_option": "Добавьте ещё вариант",
        "result_placeholder": "Результат появится здесь",
        "history": "ИСТОРИЯ",
        "restore_hint": "ЛКМ — восстановить список",
        "current_list": "ТЕКУЩИЙ СПИСОК",
        "list_stamp": "СПИСОК · {stamp}",
        "old_version": "СТАРАЯ ВЕРСИЯ",
        "need_two": "Добавьте минимум\nдва варианта",
        "need_options": "Добавьте варианты",
        "spinning": "Крутим…",
        "first_hint_title": "ЗДЕСЬ ХРАНЯТСЯ ПОСЛЕДНИЕ 50 СПИСКОВ",
        "first_hint_hover": "Наведите на риску для предпросмотра",
        "first_hint_click": "ЛКМ — восстановить выбранный список",
    },
}


class SmoothScrollbar(ttk.Scrollbar):
    """Native ttk thumb/drag behaviour with a smooth, position-accurate track click."""

    def __init__(self, parent, command, **kwargs):
        self.view_command = command
        self.animation_job = None
        self.animation_start = 0.0
        self.animation_from = 0.0
        self.animation_to = 0.0
        self.animation_duration = 0.18
        self._grid_attached = False

        super().__init__(
            parent,
            orient='vertical',
            command=command,
            style='Wheel.Vertical.TScrollbar',
            **kwargs,
        )

        # Intercept only clicks on the empty trough. Thumb dragging remains
        # handled by Tk's own class bindings, including its pixel/fraction math.
        self.bind('<Button-1>', self.on_track_click, add='+')

    def grid(self, *args, **kwargs):
        self._grid_attached = True
        return super().grid(*args, **kwargs)

    def set(self, first, last):
        # Keep the control out of the layout when the whole document fits.
        super().set(first, last)
        if self._grid_attached:
            if float(last) - float(first) >= 0.999:
                self.grid_remove()
            else:
                self.grid()

    def on_track_click(self, event):
        self.cancel_animation()

        element = self.identify(event.x, event.y).lower()
        if 'thumb' in element or 'grip' in element:
            return None

        if 'trough' not in element:
            return None

        first, last = self.get()
        visible = max(0.0, min(1.0, last - first))
        if visible >= 0.999:
            return 'break'

        delta_per_pixel = self.delta(0, 1)
        if not delta_per_pixel:
            return 'break'

        # ttk's delta() is the authoritative conversion between pixels moved
        # by the thumb and document fraction. Use it to put the thumb's centre
        # exactly under the pointer, including the theme's minimum thumb size.
        travel = (1.0 - visible) / delta_per_pixel
        thumb_height = max(0.0, self.winfo_height() - travel)
        thumb_top = first / delta_per_pixel
        thumb_center = thumb_top + thumb_height / 2

        target = first + self.delta(0, event.y - thumb_center)
        target = max(0.0, min(1.0 - visible, target))

        self.animate_to(target)
        return 'break'

    def animate_to(self, target):
        self.cancel_animation()
        self.animation_from = self.get()[0]
        self.animation_to = max(0.0, min(1.0, target))

        distance = abs(self.animation_to - self.animation_from)
        self.animation_duration = max(0.12, min(0.24, 0.12 + distance * 0.12))
        self.animation_start = time.perf_counter()
        self.animate_step()

    def animate_step(self):
        elapsed = time.perf_counter() - self.animation_start
        progress = min(1.0, elapsed / self.animation_duration)

        # Cubic ease-out: quick initial response and a soft stop.
        eased = 1.0 - (1.0 - progress) ** 3
        fraction = self.animation_from + (
            self.animation_to - self.animation_from
        ) * eased

        self.view_command('moveto', fraction)

        if progress < 1.0:
            self.animation_job = self.after(10, self.animate_step)
        else:
            self.animation_job = None
            self.view_command('moveto', self.animation_to)

    def cancel_animation(self):
        if self.animation_job is not None:
            try:
                self.after_cancel(self.animation_job)
            except tk.TclError:
                pass
            self.animation_job = None


class RoundedButton(tk.Canvas):

    def __init__(self, parent, text, command, primary=False, small=False):
        self.primary = primary
        self.small = small
        self.text = text
        self.command = command
        self.enabled = True
        self.hover = False
        self.pressed = False
        self.bg = parent.cget('bg')
        super().__init__(parent, width=164 if not small else 132, height=44 if not small else 38, bg=self.bg, highlightthickness=0, bd=0, relief='flat', takefocus=0, cursor='hand2')
        self.bind('<Configure>', lambda e: self.paint())
        self.bind('<Enter>', self.enter)
        self.bind('<Leave>', self.leave)
        self.bind('<Button-1>', self.press)
        self.bind('<ButtonRelease-1>', self.release)
        self.paint()

    def paint(self):
        w = max(100, self.winfo_width())
        h = max(34, self.winfo_height())
        s = 3
        fill = ('#7f719d' if self.pressed else '#a699c2' if self.hover else ACCENT) if self.primary else '#817493' if self.pressed else '#34394b' if self.hover else CARD
        fg = '#171323' if self.primary else '#171323' if self.pressed else TXT
        if not self.enabled:
            fill = '#292d39'
            fg = '#777f91'
        im = Image.new('RGB', (w * s, h * s), self.bg)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((1, 1, w * s - 2, h * s - 2), radius=12 * s, fill=fill)
        try:
            font = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', (12 if self.small else 13) * s)
        except OSError:
            font = ImageFont.load_default()
        d.text((w * s / 2, h * s / 2), self.text, font=font, fill=fg, anchor='mm')
        # Paint at 3x for smooth corners, then shrink to the actual widget size.
        im = im.resize((w, h), Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(im)
        self.delete('all')
        self.create_image(0, 0, anchor='nw', image=self.photo)

    def enter(self, _):
        self.hover = True
        self.paint()

    def leave(self, _):
        self.hover = False
        self.pressed = False
        self.paint()

    def press(self, _):
        if self.enabled:
            self.pressed = True
            self.paint()

    def release(self, event):
        was = self.pressed
        self.pressed = False
        self.paint()
        if was and self.enabled and (0 <= event.x <= self.winfo_width()) and (0 <= event.y <= self.winfo_height()):
            self.command()

    def config(self, cnf=None, **kw):
        if 'state' in kw:
            self.enabled = kw.pop('state') != 'disabled'
        if 'text' in kw:
            self.text = kw.pop('text')
        if kw:
            super().config(cnf, **kw)
        self.paint()
    configure = config

def make_tick():
    """Reproduce the reference wheel's 950 Hz square-wave tick (35 ms)."""
    path = os.path.join(tempfile.gettempdir(), 'fortune_wheel_reference_tick.wav')
    rate = 22050
    duration = 0.035
    frames = []
    for i in range(round(rate * duration)):
        t = i / rate
        if t < 0.004:
            env = 0.0001 * (0.05 / 0.0001) ** (t / 0.004)
        else:
            env = 0.05 * (0.0001 / 0.05) ** ((t - 0.004) / (duration - 0.004))
        v = (1 if math.sin(2 * math.pi * 950 * t) >= 0 else -1) * env
        frames.append(struct.pack('<h', int(v * 32767)))
    with wave.open(path, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(b''.join(frames))
    return path

def make_result_sound():
    """Two rising sine tones used by the reference after a result is picked."""
    path = os.path.join(tempfile.gettempdir(), 'fortune_wheel_reference_result.wav')
    rate = 22050
    duration = 0.42
    frames = []
    for i in range(round(rate * duration)):
        t = i / rate
        value = 0.0
        for freq, start, length in ((660, 0, 0.18), (880, 0.14, 0.28)):
            local = t - start
            if 0 <= local < length:
                if local < 0.004:
                    env = 0.0001 * (0.06 / 0.0001) ** (local / 0.004)
                else:
                    env = 0.06 * (0.0001 / 0.06) ** ((local - 0.004) / (length - 0.004))
                value += math.sin(2 * math.pi * freq * local) * env
        frames.append(struct.pack('<h', int(max(-1, min(1, value)) * 32767)))
    with wave.open(path, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(b''.join(frames))
    return path


def normalize_saved_items(values):
    """Restore a list accidentally serialized as one literal '\\n'-joined item."""
    if not isinstance(values, list):
        return []

    items = [str(value).strip() for value in values if str(value).strip()]

    # The affected build stored all rows in a single string containing the
    # two literal characters backslash+n. Split only this exact corruption
    # pattern; otherwise preserve the original item boundaries.
    if len(items) == 1 and r'\n' in items[0]:
        restored = [part.strip() for part in items[0].split(r'\n') if part.strip()]
        if len(restored) > 1:
            return restored

    return items


class App:

    def __init__(self, r):
        self.r = r
        r.title('Fortune Wheel')
        r.geometry('1280x900')
        r.minsize(980, 720)
        r.configure(bg=BG)
        self.configure_scrollbar_style()
        icon = os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))), 'fortune-wheel.ico')
        if os.path.exists(icon):
            try:
                r.iconbitmap(icon)
                self.window_icon = ImageTk.PhotoImage(Image.open(icon).convert('RGBA').resize((64, 64), Image.Resampling.LANCZOS))
                r.iconphoto(True, self.window_icon)
            except tk.TclError:
                pass
        self.items = ['Pizza', 'Burger', 'Sushi', 'Pasta', 'Cake']
        settings = {}
        appdata = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Roaming')
        self.state_file = os.path.join(appdata, 'FortuneWheel', 'list.json')
        legacy_state_file = os.path.join(appdata, 'FortunaWheel', 'list.json')
        self.first_launch = not (os.path.exists(self.state_file) or os.path.exists(legacy_state_file))
        self.language = 'ru'
        self.language_hover = None
        self.history = []
        self.list_history = []
        self.list_index = -1
        self.history_job = None
        self.save_job = None
        self.applying_history = False
        self.hover_index = None
        self.hint_job = None
        self.history_hover_job = None
        self.hover_fade_job = None
        self.hover_last_y = None
        self.hover_last_time = None
        self.hover_motion_level = 0.0
        self.hover_motion_at = 0.0
        self.first_launch_hint_active = False
        self.result_state = 'placeholder'
        self.result_animation_job = None
        self.result_animation_started = 0.0
        self.result_animation_frame = 0
        self.history_tooltip_job = None
        self.history_tooltip_index = None
        self.history_tooltip_value = None
        try:
            load_file = self.state_file if os.path.exists(self.state_file) else legacy_state_file
            with open(load_file, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            if isinstance(saved, list):
                self.items = normalize_saved_items(saved)
            elif isinstance(saved, dict):
                values = saved.get('items')
                if isinstance(values, list):
                    self.items = normalize_saved_items(values)
                settings = saved.get('settings', {}) if isinstance(saved.get('settings', {}), dict) else {}
                saved_language = settings.get('language', 'ru')
                self.language = saved_language if isinstance(saved_language, str) and saved_language in TEXT else 'ru'
                spin_history = saved.get('spin_history', [])
                if isinstance(spin_history, list):
                    self.history = [row for row in spin_history if isinstance(row, str)][:100]
                versions = saved.get('lists', [])
                if isinstance(versions, list):
                    for entry in versions[-50:]:
                        if isinstance(entry, dict) and isinstance(entry.get('items'), list):
                            self.list_history.append({
                                'items': normalize_saved_items(entry['items']),
                                'time': str(entry.get('time', '')),
                            })
                self.list_index = max(0, min(int(saved.get('list_index', len(self.list_history) - 1)), len(self.list_history) - 1)) if self.list_history else -1
        except (OSError, ValueError, TypeError):
            pass
        if not self.list_history:
            self.list_history = [{'items': list(self.items), 'time': ''}]
            self.list_index = 0
        elif self.list_index < 0 or self.list_index >= len(self.list_history):
            self.list_index = len(self.list_history) - 1
        self.removed = []
        self.angle = 0
        self.spinning = False
        self.last_sector = None
        self.action_undo = []
        self.tickfile = make_tick()
        self.resultfile = make_result_sound()
        self.pointer_base = self.make_pointer()
        self.pointer_photo = None
        self.pointer_kick_at = 0
        self.pointer_direction = 1
        self.timer_resolution = False
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
            self.timer_resolution = True
        except Exception:
            pass
        try:
            hdc = ctypes.windll.user32.GetDC(0)
            if hdc:
                try:
                    hz = ctypes.windll.gdi32.GetDeviceCaps(hdc, 116)
                finally:
                    ctypes.windll.user32.ReleaseDC(0, hdc)
            else:
                hz = 60
            hz = max(60, min(360, int(hz) if hz > 1 else 60))
            self.frame_period = 2 / hz if hz >= 120 else 1 / hz
        except Exception:
            self.frame_period = 1 / 60
        r.bind_all('<Control-KeyPress>', self.shortcut_dispatch)
        self.remove = tk.BooleanVar(value=bool(settings.get('remove_picked', False)))
        self.sound = tk.BooleanVar(value=bool(settings.get('click_sound', True)))
        self.build()
        self.sync()
        r.protocol('WM_DELETE_WINDOW', self.close)
        if self.first_launch:
            self.r.after(700, self.show_first_launch_hint)

    def close(self):
        # Cancel pending callbacks before saving and destroying the window.
        self.stop_result_glow()
        self.history_row_leave()
        for job_name in (
            'history_job',
            'save_job',
            'history_hover_job',
            'hover_fade_job',
            'hint_job',
        ):
            job = getattr(self, job_name, None)
            if job is not None:
                try:
                    self.r.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, job_name, None)

        try:
            self.record_list_snapshot()
            self.save_items()
        finally:
            if getattr(self, 'timer_resolution', False):
                try:
                    ctypes.windll.winmm.timeEndPeriod(1)
                except Exception:
                    pass
                self.timer_resolution = False

            try:
                self.r.destroy()
            except tk.TclError:
                pass

    def play_result(self):
        if winsound:
            try:
                winsound.PlaySound(self.resultfile, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            except Exception:
                pass

    def stop_result_glow(self):
        if self.result_animation_job is not None:
            try:
                self.r.after_cancel(self.result_animation_job)
            except tk.TclError:
                pass
            self.result_animation_job = None
        if hasattr(self, 'result_surface'):
            self.result_surface.set_fill(CARD)
            self.result.configure(bg=CARD)

    def start_result_glow(self):
        self.stop_result_glow()
        if self.result_state != 'winner':
            return
        self.result_animation_started = time.perf_counter()
        self.result_animation_frame = 0
        self.animate_result_glow()

    def animate_result_glow(self):
        self.result_animation_job = None
        if self.result_state != 'winner':
            self.stop_result_glow()
            return
        now = time.perf_counter()
        elapsed = now - self.result_animation_started
        palette = ('#7139d8', '#2458de', '#087b87', '#174fd0', '#b72669', '#8426bb')
        phase = (elapsed / 1.2) % 1.0
        position = phase * len(palette)
        index = int(position)
        blend = position - index
        blend = blend * blend * (3 - 2 * blend)
        first = palette[index]
        second = palette[(index + 1) % len(palette)]
        channels = [
            round(int(first[offset:offset + 2], 16) * (1 - blend)
                  + int(second[offset:offset + 2], 16) * blend)
            for offset in (1, 3, 5)
        ]
        color = '#{:02x}{:02x}{:02x}'.format(*channels)
        self.result_surface.set_fill(color)
        self.result.configure(bg=color)

        self.result_animation_frame += 1
        next_frame_at = self.result_animation_started + self.result_animation_frame / 25
        delay_ms = max(1, round((next_frame_at - time.perf_counter()) * 1000))
        self.result_animation_job = self.r.after(delay_ms, self.animate_result_glow)

    def make_pointer(self):
        s = 4
        # A sharp, flat pointer with a clean darker-purple edge.
        im = Image.new('RGBA', (48 * s, 60 * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        sc = lambda xy: tuple((int(v * s) for v in xy))
        d.polygon([sc(p) for p in ((5, 2), (43, 2), (24, 46))], fill='#45405b')
        d.polygon([sc(p) for p in ((10.32, 5.5), (37.68, 5.5), (24, 37.17))], fill=ACCENT)
        return im.resize((48, 60), Image.Resampling.LANCZOS)

    def t(self, key, **values):
        return TEXT[self.language][key].format(**values)

    def refresh_language_switch(self):
        for code, label in getattr(self, 'language_labels', {}).items():
            selected = code == self.language
            hovered = code == self.language_hover
            label.configure(fg=TXT if selected or hovered else MUTED, font=('Segoe UI', 9, 'bold' if selected else 'normal'))

    def language_hover_enter(self, code):
        self.language_hover = code
        self.refresh_language_switch()

    def language_hover_leave(self):
        self.language_hover = None
        self.refresh_language_switch()

    def set_language(self, code):
        if code not in TEXT or code == self.language:
            return
        self.language = code
        self.language_hover = None
        self.refresh_language_switch()
        self.list_title_label.config(text=self.t('list_title'))
        self.count.config(text=self.t('count', n=len(self.items)))
        self.dedupe_button.config(text=self.t('dedupe'))
        self.clear_button.config(text=self.t('clear'))
        self.remove_checkbox.label_text = self.t('remove_picked')
        self.remove_checkbox.repaint()
        self.restore.config(text=self.t('restore_picked'))
        self.sound_checkbox.label_text = self.t('tick_sound')
        self.sound_checkbox.repaint()
        self.spinbtn.config(text=self.t('spin') if len(self.items) > 1 else self.t('add_option'))
        self.history_title.config(text=self.t('history'))
        self.history_tooltip_title.config(text=self.t('history'))
        self.preview.itemconfigure(self.preview_hint, text=self.t('restore_hint'))
        if self.first_launch_hint_active:
            self.preview.itemconfigure(self.preview_title, text=self.t('first_hint_title'))
            self.preview.itemconfigure(self.preview_lines[0], text=self.t('first_hint_hover'))
            self.preview.itemconfigure(self.preview_lines[1], text=self.t('first_hint_click'))
        elif self.hover_index is not None and self.preview.winfo_ismapped():
            self.update_history_preview(self.hover_index)
        if self.result_state == 'placeholder':
            self.result.config(text=self.t('result_placeholder'))
        elif self.result_state == 'spinning':
            self.result.config(text=self.t('spinning'))
        self.draw()
        self.save_items()

    def build(self):
        top = tk.Frame(self.r, bg=BG)
        top.pack(fill='x', padx=(73, 28), pady=(18, 12))
        heading = tk.Frame(top, bg=BG)
        heading.pack(side='left', fill='x', expand=True)
        tk.Label(heading, text='FORTUNE WHEEL', font=('Segoe UI', 10, 'bold'), fg=ACCENT, bg=BG).pack(anchor='w')
        language_bar = tk.Frame(top, bg=BG)
        language_bar.pack(side='right', anchor='ne', pady=(0, 0))
        self.language_labels = {}
        for code in ('en', 'ru'):
            label = tk.Label(language_bar, text=code.upper(), font=('Segoe UI', 9), fg=MUTED, bg=BG, cursor='hand2')
            label.pack(side='left', padx=(0, 5) if code == 'en' else 0)
            label.bind('<Enter>', lambda event, value=code: self.language_hover_enter(value))
            label.bind('<Leave>', lambda event: self.language_hover_leave())
            label.bind('<Button-1>', lambda event, value=code: self.set_language(value))
            self.language_labels[code] = label
        self.refresh_language_switch()
        body = tk.Frame(self.r, bg=BG)
        body.pack(fill='both', expand=True, padx=28, pady=(0, 26))
        self.rail = tk.Canvas(body, width=38, bg=BG, highlightthickness=0)
        self.rail.pack(side='left', fill='y', padx=(0, 7))
        self.rail.bind('<Configure>', lambda e: self.draw_history_rail())
        self.rail.bind('<Motion>', self.history_motion)
        self.rail.bind('<Leave>', self.history_leave)
        self.rail.bind('<Button-1>', self.history_click)
        self.preview = self.rounded_surface(self.r, CARD, height=236, radius=15, outline=OUTLINE, base_bg=PANEL)
        try:
            self.preview_measure = ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf', 9).getlength
        except OSError:
            self.preview_measure = lambda value: len(value) * 6
        self.preview_title = self.preview.create_text(15, 18, text='', fill=ACCENT, font=('Segoe UI', 10, 'bold'), anchor='w')
        self.preview_lines = [self.preview.create_text(15, 44 + i * 17, text='', fill=TXT, font=('Segoe UI', 9), anchor='w') for i in range(8)]
        self.preview_more = self.preview.create_text(15, 184, text='', fill=TXT, font=('Segoe UI', 9), anchor='w')
        self.preview_hint = self.preview.create_text(15, 211, text=self.t('restore_hint'), fill=MUTED, font=('Segoe UI', 9), anchor='w')
        left_surface = self.rounded_surface(body, PANEL, radius=15, outline=OUTLINE, base_bg=BG)
        left_surface.configure(width=320)
        left_surface.pack(side='left', fill='y', padx=(0, 18))
        left = tk.Frame(left_surface, bg=PANEL)
        self.left_panel = left
        self.embed_surface(left_surface, left, inset=7)
        left.pack_propagate(False)
        self.list_title_label = self.label(left, self.t('list_title'), 10, MUTED, True)
        self.list_title_label.pack(anchor='w', padx=20, pady=(20, 10))
        self.text_surface = self.rounded_surface(left, CARD, height=280, radius=13)
        self.text_surface.pack(fill='x', padx=16)

        text_area = tk.Frame(self.text_surface, bg=CARD, bd=0, highlightthickness=0)
        text_area.grid_rowconfigure(0, weight=1)
        text_area.grid_columnconfigure(0, weight=1)

        self.text = tk.Text(
            text_area,
            bg=CARD,
            fg=TXT,
            insertbackground=TXT,
            selectbackground='#4d426b',
            relief='flat',
            font=('Segoe UI', 12),
            padx=12,
            pady=10,
            wrap='word',
            height=11,
            undo=True,
            maxundo=-1,
        )
        self.list_scrollbar = SmoothScrollbar(
            text_area,
            command=self.text.yview,
        )
        self.text.configure(yscrollcommand=self.list_scrollbar.set)

        self.text.grid(row=0, column=0, sticky='nsew')
        self.list_scrollbar.grid(row=0, column=1, sticky='ns', padx=(2, 3), pady=5)

        self.embed_surface(self.text_surface, text_area, inset=9)
        self.text.insert('1.0', '\n'.join(self.items))
        self.bind_scroll_wheel(self.text)
        self.text.bind('<KeyRelease>', lambda e: self.sync())
        tags = list(self.text.bindtags())
        tags.insert(1, tags.pop(tags.index('all')))
        self.text.bindtags(tuple(tags))
        self.count = self.label(left, '', 10, MUTED)
        self.count.pack(anchor='w', padx=20, pady=10)
        nav = tk.Frame(left, bg=PANEL)
        nav.pack(fill='x', padx=16, pady=(0, 8))
        nav.columnconfigure(0, weight=1, uniform='nav')
        nav.columnconfigure(1, weight=1, uniform='nav')
        self.list_back = self.btn(nav, '<', lambda: self.move_list(-1), small=True)
        self.list_back.grid(row=0, column=0, sticky='ew', padx=(0, 4))
        self.list_forward = self.btn(nav, '>', lambda: self.move_list(1), small=True)
        self.list_forward.grid(row=0, column=1, sticky='ew', padx=(4, 0))
        row = tk.Frame(left, bg=PANEL)
        row.pack(fill='x', padx=16)
        row.columnconfigure(0, weight=1, uniform='actions')
        row.columnconfigure(1, weight=1, uniform='actions')
        self.dedupe_button = self.btn(row, self.t('dedupe'), self.dedupe)
        self.dedupe_button.grid(row=0, column=0, sticky='ew', padx=(0, 4))
        self.clear_button = self.btn(row, self.t('clear'), self.clear)
        self.clear_button.grid(row=0, column=1, sticky='ew', padx=(4, 0))

        hist = tk.Frame(left, bg=PANEL)
        hist.pack(fill='x', padx=16, pady=(14, 14))
        self.history_title = self.label(hist, self.t('history'), 10, MUTED, True)
        self.history_title.pack(anchor='w', padx=4, pady=(0, 5))
        hist_surface = self.rounded_surface(hist, CARD, height=280, radius=12)
        hist_surface.pack(fill='x')
        history_area = tk.Frame(hist_surface, bg=CARD, bd=0, highlightthickness=0)
        history_area.grid_rowconfigure(0, weight=1)
        history_area.grid_columnconfigure(0, weight=1)

        self.history_box = tk.Listbox(
            history_area,
            bg=CARD,
            fg=TXT,
            relief='flat',
            font=('Segoe UI', 10),
            height=10,
            highlightthickness=0,
            selectbackground='#34394a',
            activestyle='none',
        )
        self.history_scrollbar = SmoothScrollbar(
            history_area,
            command=self.history_box.yview,
        )
        self.history_box.configure(yscrollcommand=self.history_scrollbar.set)

        self.history_box.grid(row=0, column=0, sticky='nsew')
        self.history_scrollbar.grid(row=0, column=1, sticky='ns', padx=(2, 3), pady=3)
        for history_row in self.history:
            self.history_box.insert(tk.END, history_row)
        self.history_box.bind('<Motion>', self.history_row_motion)
        self.history_box.bind('<Leave>', self.history_row_leave)

        self.embed_surface(hist_surface, history_area, inset=7)
        self.history_surface = hist_surface
        left.bind('<Configure>', self.resize_left_cards, add='+')

        self.history_measure_font = tkfont.Font(self.r, font=('Segoe UI', 10))
        self.history_tooltip = self.rounded_surface(
            self.r, CARD, height=68, radius=15, outline=OUTLINE, base_bg=PANEL
        )
        tooltip_content = tk.Frame(self.history_tooltip, bg=CARD)
        self.history_tooltip_title = tk.Label(
            tooltip_content, text=self.t('history'), font=('Segoe UI', 10, 'bold'),
            fg=ACCENT, bg=CARD, anchor='w'
        )
        self.history_tooltip_title.pack(anchor='w', pady=(0, 3))
        self.history_tooltip_text = tk.Label(
            tooltip_content, text='', font=('Segoe UI', 9), fg=TXT, bg=CARD,
            anchor='w', justify='left'
        )
        self.history_tooltip_text.pack(fill='x')
        self.embed_surface(self.history_tooltip, tooltip_content, inset=12)
        self.history_tooltip.place_forget()

        right_surface = self.rounded_surface(body, PANEL, radius=15, outline=OUTLINE, base_bg=BG)
        right_surface.pack(side='left', fill='both', expand=True)
        right = tk.Frame(right_surface, bg=PANEL)
        self.embed_surface(right_surface, right, inset=7)
        self.canvas = tk.Canvas(right, bg=PANEL, highlightthickness=0)
        self.canvas.pack(fill='both', expand=True, padx=10, pady=12)
        self.canvas.bind('<Configure>', lambda e: self.draw())
        self.canvas.bind('<Button-1>', self.click_wheel)
        self.spinbtn = self.btn(right, self.t('spin'), self.spin, primary=True)
        self.spinbtn.pack(pady=(0, 16))
        self.result_surface = self.rounded_surface(right, CARD, height=72, radius=14)
        self.result_surface.pack(fill='x', padx=26, pady=(0, 8))
        self.result = tk.Label(self.result_surface, text=self.t('result_placeholder'), bg=CARD, fg=MUTED, font=('Segoe UI', 14, 'bold'), pady=10)
        self.embed_surface(self.result_surface, self.result, inset=7)
        settings = tk.Frame(right, bg=PANEL)
        settings.pack(fill='x', padx=26, pady=(0, 14))
        settings.columnconfigure(0, weight=1, uniform='wheel-settings')
        settings.columnconfigure(1, weight=1, uniform='wheel-settings')
        self.remove_checkbox = self.checkbox(settings, self.t('remove_picked'), self.remove, self.sync)
        self.sound_checkbox = self.checkbox(settings, self.t('tick_sound'), self.sound, self.settings_changed)
        self.restore = self.btn(settings, self.t('restore_picked'), self.undo)
        self.restore.configure(state='disabled')
        self.settings_panel = settings
        self.settings_wide_layout = None
        settings.bind('<Configure>', self.layout_settings_panel)
        self.layout_settings_panel()
        self.r.after_idle(self.refresh_scrollbars)

    def layout_settings_panel(self, _event=None):
        wide = self.settings_panel.winfo_width() >= 640
        if wide == self.settings_wide_layout:
            return
        self.settings_wide_layout = wide
        if wide:
            self.remove_checkbox.grid(row=0, column=0, sticky='w')
            self.sound_checkbox.grid(row=0, column=1, sticky='w')
            self.restore.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(3, 0))
        else:
            self.remove_checkbox.grid(row=0, column=0, columnspan=2, sticky='w')
            self.restore.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(3, 0))
            self.sound_checkbox.grid(row=2, column=0, columnspan=2, sticky='w', pady=(2, 0))

    def resize_left_cards(self, _event=None):
        panel_height = self.left_panel.winfo_height()
        if panel_height <= 1:
            return
        card_height = max(180, min(280, (panel_height - 224) // 2))
        self.text_surface.configure(height=card_height)
        self.history_surface.configure(height=card_height)

    def click_wheel(self, event):
        if len(self.items) < 2 or not hasattr(self, 'wheel_hitbox'):
            return
        cx, cy, radius = self.wheel_hitbox
        if (event.x - cx) ** 2 + (event.y - cy) ** 2 <= radius ** 2:
            self.spin()
            return 'break'

    def configure_scrollbar_style(self):
        style = ttk.Style(self.r)

        # The clam theme exposes portable drawing options on Windows, macOS
        # and Linux; the wheel itself uses ordinary Tk widgets and is unchanged.
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass

        def make_thumb(color):
            scale = 4
            width, height = 12, 40
            image = Image.new('RGBA', (width * scale, height * scale), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle(
                (3 * scale, 0, 9 * scale - 1, height * scale - 1),
                radius=3 * scale,
                fill=color,
            )
            image = image.resize((width, height), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(image)

        self.scrollbar_images = (
            make_thumb('#697486'),
            make_thumb('#8792a6'),
            make_thumb('#a18fc7'),
        )

        if 'Wheel.Scrollbar.thumb' not in style.element_names():
            style.element_create(
                'Wheel.Scrollbar.thumb',
                'image',
                self.scrollbar_images[0],
                ('active', self.scrollbar_images[1]),
                ('pressed', self.scrollbar_images[2]),
                border=(4, 14, 4, 14),
                sticky='ns',
            )

        # Remove arrow buttons. The thumb length is still calculated by ttk
        # from the real first/last fractions supplied by Text and Listbox.
        style.layout(
            'Wheel.Vertical.TScrollbar',
            [
                (
                    'Vertical.Scrollbar.trough',
                    {
                        'sticky': 'ns',
                        'children': [
                            (
                                'Wheel.Scrollbar.thumb',
                                {'expand': '1', 'sticky': 'nswe'},
                            )
                        ],
                    },
                )
            ],
        )
        style.configure(
            'Wheel.Vertical.TScrollbar',
            background=CARD,
            troughcolor=CARD,
            bordercolor=CARD,
            lightcolor=CARD,
            darkcolor=CARD,
            arrowsize=0,
            width=14,
            sliderlength=22,
        )

    def refresh_scrollbars(self):
        if hasattr(self, 'text') and hasattr(self, 'list_scrollbar'):
            self.list_scrollbar.set(*self.text.yview())
        if hasattr(self, 'history_box') and hasattr(self, 'history_scrollbar'):
            self.history_scrollbar.set(*self.history_box.yview())

    def bind_scroll_wheel(self, widget):
        def scroll(event):
            scrollbar = (
                self.list_scrollbar if widget is self.text
                else self.history_scrollbar if widget is self.history_box
                else None
            )
            if scrollbar is not None:
                scrollbar.cancel_animation()

            if getattr(event, 'delta', 0):
                units = -int(event.delta / 120)
                if units == 0:
                    units = -1 if event.delta > 0 else 1
            elif getattr(event, 'num', None) == 4:
                units = -1
            elif getattr(event, 'num', None) == 5:
                units = 1
            else:
                return
            widget.yview_scroll(units, 'units')
            return 'break'

        widget.bind('<MouseWheel>', scroll)
        widget.bind('<Button-4>', scroll)
        widget.bind('<Button-5>', scroll)

    def rounded_surface(self, parent, color, height=0, radius=12, outline=None, base_bg=None):
        bg = base_bg or parent.cget('bg')
        surface = tk.Canvas(parent, bg=bg, highlightthickness=0, bd=0, height=height)
        fill_color = color
        outline_color = outline
        outline_width = 1

        def paint(event=None):
            w = max(1, event.width if event is not None else surface.winfo_width())
            h = max(1, event.height if event is not None else surface.winfo_height())
            scale = 2
            im = Image.new('RGB', (w * scale, h * scale), bg)
            d = ImageDraw.Draw(im)
            d.rounded_rectangle(
                (0, 0, w * scale - 1, h * scale - 1),
                radius=radius * scale,
                fill=fill_color,
                outline=outline_color,
                width=outline_width * scale if outline_color else 1,
            )
            surface.photo = ImageTk.PhotoImage(im.resize((w, h), Image.Resampling.LANCZOS))
            if getattr(surface, 'background_id', None):
                surface.itemconfig(surface.background_id, image=surface.photo)
            else:
                surface.background_id = surface.create_image(0, 0, anchor='nw', image=surface.photo)
            surface.tag_lower(surface.background_id)
            if getattr(surface, 'inner_id', None):
                surface.itemconfigure(surface.inner_id, width=max(1, w - 2 * surface.inset), height=max(1, h - 2 * surface.inset))

        def set_outline(value, width=1):
            nonlocal outline_color, outline_width
            outline_color = value
            outline_width = max(1, int(width))
            paint()

        def set_fill(value):
            nonlocal fill_color
            fill_color = value
            paint()

        surface.set_outline = set_outline
        surface.set_fill = set_fill
        surface.bind('<Configure>', paint)
        return surface

    def embed_surface(self, surface, widget, inset=8):
        surface.inset = inset
        surface.inner_id = surface.create_window(inset, inset, anchor='nw', window=widget, width=100, height=max(1, surface.winfo_reqheight() - 2 * inset))
        surface.bind('<Configure>', lambda e: surface.itemconfigure(surface.inner_id, width=max(1, e.width - 2 * inset), height=max(1, e.height - 2 * inset)), add='+')

    def label(self, p, t, s, c, b=False):
        return tk.Label(p, text=t, font=('Segoe UI', s, 'bold' if b else 'normal'), fg=c, bg=p.cget('bg'))

    def btn(self, p, t, cmd, small=False, primary=False):
        return RoundedButton(p, t, cmd, primary=primary, small=small)

    def checkbox(self, p, label, var, command):
        box = tk.Canvas(p, width=310, height=38, bg=PANEL, highlightthickness=0, cursor='hand2')
        box.label_text = label
        box.enabled = True

        def paint():
            scale = 3
            im = Image.new('RGB', (930, 114), PANEL)
            d = ImageDraw.Draw(im)
            col = ACCENT if var.get() else '#3a4050'
            d.rounded_rectangle((3, 15, 81, 93), radius=22, fill=col)
            if var.get():
                d.line([(22, 55), (36, 69), (63, 38)], fill='#171323', width=9, joint='curve')
            try:
                font = ImageFont.truetype('segoeui.ttf', 33)
            except OSError:
                font = ImageFont.load_default()
            d.text((112, 57), box.label_text, font=font, fill=TXT if box.enabled else MUTED, anchor='lm')
            im = im.resize((310, 38), Image.Resampling.LANCZOS)
            box.photo = ImageTk.PhotoImage(im)
            box.delete('all')
            box.create_image(0, 0, anchor='nw', image=box.photo)

        def toggle(_=None):
            if not box.enabled:
                return
            var.set(not var.get())
            paint()
            command()
        box.bind('<Button-1>', toggle)
        var.trace_add('write', lambda *_: paint())
        box.repaint = paint
        paint()
        return box

    def shortcut_undo(self, event=None):
        if self.spinning:
            return 'break'
        if self.action_undo:
            self.undo_action()
            return 'break'
        try:
            self.text.edit_undo()
            self.sync()
        except tk.TclError:
            self.move_list(-1)
        return 'break'

    def shortcut_redo(self, event=None):
        if self.spinning:
            return 'break'
        try:
            self.text.edit_redo()
            self.sync()
        except tk.TclError:
            self.move_list(1)
        return 'break'

    def shortcut_dispatch(self, event):
        if event.widget is not self.text:
            return None
        key = {65: 'a', 67: 'c', 86: 'v', 88: 'x', 89: 'y', 90: 'z'}.get(getattr(event, 'keycode', 0), event.keysym.lower())
        if key == 'a':
            self.text.tag_add('sel', '1.0', 'end-1c')
            self.text.mark_set('insert', 'end-1c')
            self.text.see('insert')
            return 'break'
        if key == 'c':
            return self.shortcut_copy(event)
        if key == 'x':
            return self.shortcut_cut(event)
        if key == 'v':
            return self.shortcut_paste(event)
        if key == 'z':
            return self.shortcut_undo(event)
        if key == 'y':
            return self.shortcut_redo(event)
        return None

    def shortcut_copy(self, event=None):
        try:
            value = self.text.get('sel.first', 'sel.last')
        except tk.TclError:
            return 'break'
        self.r.clipboard_clear()
        self.r.clipboard_append(value)
        return 'break'

    def shortcut_cut(self, event=None):
        try:
            value = self.text.get('sel.first', 'sel.last')
            self.r.clipboard_clear()
            self.r.clipboard_append(value)
            self.text.edit_separator()
            self.text.delete('sel.first', 'sel.last')
            self.text.edit_separator()
            self.sync()
        except tk.TclError:
            pass
        return 'break'

    def shortcut_paste(self, event=None):
        try:
            value = self.r.clipboard_get()
        except tk.TclError:
            return 'break'
        try:
            self.text.edit_separator()
            try:
                self.text.delete('sel.first', 'sel.last')
            except tk.TclError:
                pass
            self.text.insert('insert', value)
            self.text.edit_separator()
            self.sync()
        except tk.TclError:
            pass
        return 'break'

    def save_action(self):
        self.action_undo.append((self.text.get('1.0', 'end-1c'), list(self.removed)))
        self.action_undo = self.action_undo[-100:]

    def undo_action(self):
        if self.spinning or not self.action_undo:
            return
        text, removed = self.action_undo.pop()
        self.removed = removed
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', text)
        self.restore.config(state='normal' if self.removed else 'disabled')
        self.sync()

    def sync(self):
        if not hasattr(self, 'text'):
            return
        self.items = [x.strip() for x in self.text.get('1.0', 'end-1c').splitlines() if x.strip()]
        self.schedule_save()
        self.count.config(text=self.t('count', n=len(self.items)))
        self.spinbtn.config(state='normal' if len(self.items) > 1 and (not self.spinning) else 'disabled', text=self.t('spin') if len(self.items) > 1 else self.t('add_option'))
        self.draw()
        self.update_list_nav()
        self.draw_history_rail()
        if hasattr(self, 'list_scrollbar'):
            self.r.after_idle(self.refresh_scrollbars)
        if not self.applying_history:
            if self.history_job:
                self.r.after_cancel(self.history_job)
            self.history_job = self.r.after(2000, self.record_list_snapshot)

    def schedule_save(self):
        # Avoid rewriting the JSON file for every keystroke.
        if self.save_job is not None:
            try:
                self.r.after_cancel(self.save_job)
            except tk.TclError:
                pass
        self.save_job = self.r.after(600, self._run_scheduled_save)

    def _run_scheduled_save(self):
        self.save_job = None
        self.save_items()

    def settings_changed(self):
        self.save_items()

    def save_items(self):
        if self.save_job is not None:
            try:
                self.r.after_cancel(self.save_job)
            except tk.TclError:
                pass
            self.save_job = None

        try:
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
            tmp = self.state_file + '.tmp'
            state = {'items': self.items, 'settings': {'remove_picked': bool(self.remove.get()), 'click_sound': bool(self.sound.get()), 'language': self.language}, 'lists': self.list_history[-50:], 'list_index': self.list_index, 'spin_history': self.history[:100]}
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.state_file)
        except OSError:
            pass

    def record_list_snapshot(self):
        self.history_job = None
        current = list(self.items)
        if not self.list_history:
            self.list_history.append({
                'items': current,
                'time': ''
            })
            self.list_index = 0
            self.save_items()
            return
        
        signature = tuple((''.join(item.split()) for item in current))
        if self.list_index >= 0:
            previous = self.list_history[self.list_index]['items']
            if tuple((''.join(item.split()) for item in previous)) == signature:
                self.list_history[self.list_index]['items'] = current
                self.save_items()
                return
        from datetime import datetime
        self.list_history.append({'items': current, 'time': datetime.now().strftime('%d.%m %H:%M:%S')})
        self.list_history = self.list_history[-50:]
        self.list_index = len(self.list_history) - 1
        self.update_list_nav()
        self.draw_history_rail()
        self.save_items()

    def update_list_nav(self):
        if not hasattr(self, 'list_back'):
            return
        locked = self.spinning
        self.list_back.configure(state='disabled' if locked or self.list_index <= 0 else 'normal')
        self.list_forward.configure(state='disabled' if locked or self.list_index >= len(self.list_history) - 1 else 'normal')
        self.dedupe_button.configure(state='disabled' if locked else 'normal')
        self.clear_button.configure(state='disabled' if locked else 'normal')
        self.restore.configure(state='disabled' if locked or not self.removed else 'normal')
        self.remove_checkbox.enabled = not locked
        self.remove_checkbox.repaint()

    def move_list(self, delta):
        if self.spinning:
            return
        target = self.list_index + delta
        if not 0 <= target < len(self.list_history):
            return
        if self.history_job:
            self.r.after_cancel(self.history_job)
            self.history_job = None
        self.list_index = target
        self.items = list(self.list_history[target]['items'])
        self.removed = []
        self.action_undo.clear()
        self.applying_history = True
        self.text.config(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(self.items))
        self.restore.config(state='disabled')
        self.applying_history = False
        self.sync()
        self.update_list_nav()

    def draw_history_rail(self):
        if not hasattr(self, 'rail'):
            return
        c = self.rail
        n = len(self.list_history)
        if not n:
            c.delete('all')
            self.rail_items = []
            return
        h = max(1, c.winfo_height())
        spacing = min(12, max(2, (h - 20) / max(1, n - 1)))
        start = (h - spacing * (n - 1)) / 2
        self.rail_positions = [start + i * spacing for i in range(n)]
        if len(getattr(self, 'rail_items', [])) != n:
            c.delete('all')
            self.rail_items = [c.create_line(0, 0, 0, 0, capstyle='round') for _ in range(n)]
        now = time.perf_counter()
        fade = self.hover_motion_level * math.exp(-max(0, now - self.hover_motion_at) * 9)
        normal = (53, 57, 71)
        accent = tuple((int(ACCENT[i:i + 2], 16) for i in (1, 3, 5)))
        strength = 1 - fade
        hover_color = '#' + ''.join((f'{round(normal[j] + (accent[j] - normal[j]) * strength):02x}' for j in range(3)))
        for i in range(n):
            y = self.rail_positions[i]
            dist = abs(i - self.hover_index) if self.hover_index is not None else 99
            length = 7 if i == self.list_index and i != self.hover_index else 25 if i == self.hover_index else max(7, round(7 + 11.34 * math.exp(-max(0, dist - 1) / 1.15))) if self.hover_index is not None else 7
            color = hover_color if i == self.hover_index else ACCENT if i == self.list_index else '#353947'
            c.coords(self.rail_items[i], 3, y, 3 + length, y)
            c.itemconfigure(self.rail_items[i], fill=color, width=3 if i == self.list_index or i == self.hover_index else 2)

    def history_index_at(self, y):
        return min(range(len(self.rail_positions)), key=lambda i: abs(self.rail_positions[i] - y)) if getattr(self, 'rail_positions', []) else 0

    def history_motion(self, event):
        self.pending_hover_y = event.y
        self.pending_hover_root_y = event.y_root
        if self.history_hover_job is None:
            self.history_hover_job = self.r.after(16, self.process_history_motion)

    def process_history_motion(self):
        self.history_hover_job = None
        now = time.perf_counter()
        y = self.pending_hover_y
        previous_fade = self.hover_motion_level * math.exp(-max(0, now - self.hover_motion_at) * 9)
        if self.hover_last_y is not None and self.hover_last_time is not None:
            speed = abs(y - self.hover_last_y) / max(0.001, now - self.hover_last_time)
            target_fade = min(1.0, speed / 200)
            self.hover_motion_level = previous_fade + (target_fade - previous_fade) * 0.75
        else:
            self.hover_motion_level = previous_fade
        self.hover_motion_at = now
        self.hover_last_y = y
        self.hover_last_time = now
        event = type('Event', (), {'y': self.pending_hover_y, 'y_root': self.pending_hover_root_y})()
        self.history_hover(event)
        if self.hover_fade_job is None:
            self.hover_fade_job = self.r.after(16, self.fade_hover_rail)

    def fade_hover_rail(self):
        self.hover_fade_job = None
        if self.hover_index is None:
            return
        self.draw_history_rail()
        fade = self.hover_motion_level * math.exp(-max(0, time.perf_counter() - self.hover_motion_at) * 9)
        if fade > 0.015:
            self.hover_fade_job = self.r.after(16, self.fade_hover_rail)
        else:
            self.hover_motion_level = 0.0
            self.draw_history_rail()

    def update_history_preview(self, i):
        entry = self.list_history[i]
        if i == self.list_index:
            title = self.t('current_list')
        else:
            title = self.t('list_stamp', stamp=entry.get('time') or self.t('old_version'))
        self.preview.itemconfigure(self.preview_title, text=title)
        rows = []
        for value in entry['items'][:8]:
            text = value
            while self.preview_measure(text) > 264 and len(text) > 2:
                text = text[:-2] + '…'
            rows.append(text)
        for index, item in enumerate(self.preview_lines):
            self.preview.itemconfigure(item, text=rows[index] if index < len(rows) else '')
        self.preview.itemconfigure(self.preview_more, text='…' if len(entry['items']) > 8 else '')

    def history_hover(self, event):
        if not self.list_history:
            return
        i = self.history_index_at(event.y)
        changed = i != self.hover_index
        if changed:
            self.hover_index = i
            self.update_history_preview(i)
        self.draw_history_rail()
        if changed or not self.preview.winfo_ismapped():
            rail_top = self.rail.winfo_rooty() - self.r.winfo_rooty()
            marker_y = rail_top + self.rail_positions[i]
            y = max(70, min(self.r.winfo_height() - 236, round(marker_y - 118)))
            x = self.rail.winfo_rootx() - self.r.winfo_rootx() + 45
            if self.preview.winfo_ismapped():
                self.preview.place_configure(x=x, y=y)
            else:
                self.preview.place(x=x, y=y, width=300, height=236)
            tk.Misc.tkraise(self.preview)
            self.preview.update_idletasks()

    def history_leave(self, _=None):
        if self.history_hover_job is not None:
            try:
                self.r.after_cancel(self.history_hover_job)
            except tk.TclError:
                pass
            self.history_hover_job = None
        if self.hover_fade_job is not None:
            try:
                self.r.after_cancel(self.hover_fade_job)
            except tk.TclError:
                pass
            self.hover_fade_job = None
        self.hover_index = None
        self.hover_last_y = None
        self.hover_last_time = None
        self.hover_motion_level = 0.0
        self.first_launch_hint_active = False
        self.draw_history_rail()
        self.preview.place_forget()

    def history_row_motion(self, event):
        try:
            index = self.history_box.nearest(event.y)
            bbox = self.history_box.bbox(index)
        except tk.TclError:
            return
        if bbox is None or not bbox[1] <= event.y < bbox[1] + bbox[3]:
            self.history_row_leave()
            return
        value = self.history_box.get(index)
        if self.history_measure_font.measure(value) <= self.history_box.winfo_width() - 20:
            self.history_row_leave()
            return
        if index == self.history_tooltip_index and value == self.history_tooltip_value:
            return
        self.history_row_leave()
        self.history_tooltip_index = index
        self.history_tooltip_value = value
        self.history_tooltip_job = self.r.after(
            140, lambda i=index, text=value: self.show_history_tooltip(i, text)
        )

    def show_history_tooltip(self, index, value):
        self.history_tooltip_job = None
        if index != self.history_tooltip_index or index >= self.history_box.size():
            return
        try:
            bbox = self.history_box.bbox(index)
            if bbox is None or self.history_box.get(index) != value:
                self.history_row_leave()
                return
        except tk.TclError:
            self.history_row_leave()
            return

        root_left = self.r.winfo_rootx()
        root_right = root_left + self.r.winfo_width()
        box_left = self.history_box.winfo_rootx()
        box_right = box_left + self.history_box.winfo_width()
        x = box_right + 12
        max_width = root_right - x - 12
        if max_width < 240:
            x = max(root_left + 12, box_left - 332)
            max_width = root_right - x - 12
        max_width = max(180, max_width)
        measured = self.history_measure_font.measure(value)
        width = min(max(320, measured + 28), max_width)
        wrap_width = max(150, width - 28)
        lines = max(1, math.ceil(measured / wrap_width))
        height = min(170, max(62, 33 + lines * 17))
        self.history_tooltip_text.configure(text=value, wraplength=wrap_width)
        self.history_tooltip.configure(width=width, height=height)

        row_center_y = self.history_box.winfo_rooty() + bbox[1] + bbox[3] / 2
        y = round(row_center_y - height / 2)
        root_top = self.r.winfo_rooty()
        y = max(root_top + 8, min(y, root_top + self.r.winfo_height() - height - 8))
        self.history_tooltip.place(
            x=x - root_left, y=y - root_top, width=width, height=height
        )
        tk.Misc.tkraise(self.history_tooltip)

    def history_row_leave(self, _event=None):
        if self.history_tooltip_job is not None:
            try:
                self.r.after_cancel(self.history_tooltip_job)
            except tk.TclError:
                pass
            self.history_tooltip_job = None
        self.history_tooltip_index = None
        self.history_tooltip_value = None
        if hasattr(self, 'history_tooltip'):
            self.history_tooltip.place_forget()

    def history_click(self, event):
        if self.spinning:
            return
        if self.list_history:
            i = self.history_index_at(event.y)
            self.move_list(i - self.list_index)
            self.history_hover(type('Event', (), {'y': event.y, 'y_root': event.y_root})())
            self.update_history_preview(i)

    def show_first_launch_hint(self):
        self.history_hover(type('Event', (), {'y': 12, 'y_root': self.rail.winfo_rooty() + 12})())
        self.first_launch_hint_active = True
        self.preview.itemconfigure(self.preview_title, text=self.t('first_hint_title'))
        self.preview.itemconfigure(self.preview_lines[0], text=self.t('first_hint_hover'))
        self.preview.itemconfigure(self.preview_lines[1], text=self.t('first_hint_click'))
        for item in self.preview_lines[2:]:
            self.preview.itemconfigure(item, text='')
        if self.hint_job:
            self.r.after_cancel(self.hint_job)
        self.hint_job = self.r.after(5000, self.history_leave)

    def set_items(self, v):
        if self.spinning:
            return
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', v)
        self.removed = []
        self.restore.config(state='disabled')
        self.sync()

    def clear(self):
        if self.spinning:
            return
        self.stop_result_glow()
        self.save_action()
        self.set_items('')
        self.result_state = 'placeholder'
        self.result.config(text=self.t('result_placeholder'))

    def dedupe(self):
        if self.spinning:
            return
        self.save_action()
        seen = set()
        a = []
        for x in self.text.get('1.0', 'end-1c').splitlines():
            if x.strip() and x.strip().casefold() not in seen:
                seen.add(x.strip().casefold())
                a.append(x.strip())
        self.set_items('\n'.join(a))

    def undo(self):
        if self.spinning:
            return
        if self.removed:
            self.save_action()
            self.set_items('\n'.join(self.items + self.removed))
            self.removed = []

    def draw(self):
        if not hasattr(self, 'canvas'):
            return
        c = self.canvas
        w = max(c.winfo_width(), 280)
        h = max(c.winfo_height(), 280)
        d = max(180, min(w, h) - 26)
        scale = 2
        key = (tuple(self.items), d, self.language if len(self.items) < 2 else None)
        if getattr(self, 'wheel_cache_key', None) != key:
            size = d * scale
            cx = cy = size / 2
            R = size / 2 - 5 * scale
            base = Image.new('RGB', (size, size), PANEL)
            dr = ImageDraw.Draw(base)
            dr.ellipse((cx - R - 7 * scale, cy - R - 7 * scale, cx + R + 7 * scale, cy + R + 7 * scale), fill='#292538')
            if len(self.items) < 2:
                dr.ellipse((cx - R, cy - R, cx + R, cy + R), fill='#293343', outline='#3b465b', width=3 * scale)
                try:
                    f = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', 15 * scale)
                except OSError:
                    f = ImageFont.load_default()
                dr.multiline_text((cx, cy), self.t('need_two') if self.items else self.t('need_options'), fill='#d6dced', font=f, anchor='mm', align='center', spacing=5 * scale)
            else:
                n = len(self.items)
                step = 360 / n
                bounds = (cx - R, cy - R, cx + R, cy + R)
                for i, name in enumerate(self.items):
                    start = 90 - i * step
                    end = start - step
                    dr.pieslice(bounds, -start, -end, fill=PALETTE[i % len(PALETTE)], outline='#f6f7fb', width=2 * scale)
                    mid = (start + end) / 2
                    theta = math.radians(mid)
                    radius = R * 0.57
                    tx = cx + math.cos(theta) * radius
                    ty = cy - math.sin(theta) * radius
                    max_cross = 2 * radius * math.sin(math.radians(step / 2)) * 0.72
                    px = max(8, min(24, int(d / 21), int(max_cross / 1.35))) * scale
                    try:
                        f = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', px)
                    except OSError:
                        f = ImageFont.load_default()
                    txt = name[:32]
                    radial_limit = max(22, R * 0.76)
                    while f.getlength(txt) > radial_limit and px > 8 * scale:
                        px -= scale
                        try:
                            f = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', px)
                        except OSError:
                            break
                    while f.getlength(txt) > radial_limit and len(txt) > 3:
                        txt = txt[:-2] + '…'
                    bb = f.getbbox(txt)
                    tw = max(1, bb[2] - bb[0] + 8 * scale)
                    th = max(1, bb[3] - bb[1] + 8 * scale)
                    layer = Image.new('RGBA', (tw, th), (0, 0, 0, 0))
                    ImageDraw.Draw(layer).text((tw / 2, th / 2), txt, font=f, fill='white', anchor='mm')
                    rot = mid
                    while rot > 90:
                        rot -= 180
                    while rot < -90:
                        rot += 180
                    layer = layer.rotate(rot, resample=Image.Resampling.BICUBIC, expand=True)
                    lx = int(tx - layer.width / 2)
                    ly = int(ty - layer.height / 2)
                    mask = Image.new('L', (size, size), 0)
                    ImageDraw.Draw(mask).pieslice(bounds, -start, -end, fill=255)
                    crop = mask.crop((lx, ly, lx + layer.width, ly + layer.height))
                    alpha = ImageChops.multiply(layer.getchannel('A'), crop)
                    base.paste(layer, (lx, ly), alpha)
                ImageDraw.Draw(base).ellipse((cx - 21 * scale, cy - 21 * scale, cx + 21 * scale, cy + 21 * scale), fill='#f7f5ff', outline='#45405b', width=4 * scale)
            self.wheel_cache_key = key
            self.wheel_anim_base = base
            self.wheel_base = base.resize((d, d), Image.Resampling.LANCZOS)
        # Rotate the cached wheel image at display size to keep animation smooth.
        resample = Image.Resampling.BILINEAR if self.spinning else Image.Resampling.BICUBIC
        im = self.wheel_base.rotate(-self.angle, resample=resample, fillcolor=PANEL)
        self.wheel_photo = ImageTk.PhotoImage(im)
        pos = (w / 2, h / 2 + 14)
        self.wheel_hitbox = (pos[0], pos[1], d / 2)
        if getattr(self, 'wheel_image_id', None):
            c.coords(self.wheel_image_id, *pos)
            c.itemconfig(self.wheel_image_id, image=self.wheel_photo)
        else:
            self.wheel_image_id = c.create_image(*pos, image=self.wheel_photo)
            self.pointer_id = c.create_image(w / 2 - 24, h / 2 + 20 - d / 2 - 31, image=self.pointer_photo, anchor='nw')
        now = time.perf_counter()
        kick = self.pointer_direction * 24 * math.exp(-max(0, now - self.pointer_kick_at) * 18) if self.pointer_kick_at else 0
        pin = self.pointer_base.rotate(kick, resample=Image.Resampling.BICUBIC, center=(24, 7))
        self.pointer_photo = ImageTk.PhotoImage(pin)
        c.coords(self.pointer_id, w / 2 - 24, h / 2 + 20 - d / 2 - 31)
        c.itemconfig(self.pointer_id, image=self.pointer_photo)

    def spin(self):
        if self.spinning or len(self.items) < 2:
            return
        self.stop_result_glow()
        self.spinning = True
        self.spin_items = list(self.items)
        self.remove_on_spin = self.remove.get()
        self.spin_index = secrets.randbelow(len(self.spin_items))
        self.text.config(state='disabled')
        self.spinbtn.config(state='disabled')
        self.update_list_nav()
        self.result_state = 'spinning'
        self.result.config(text=self.t('spinning'), fg=MUTED)
        self.duration = 4800
        self.started = time.perf_counter()
        self.last_frame = self.started
        self.startangle = self.angle
        step = 360 / len(self.spin_items)
        frac = 0.12 + secrets.randbelow(761) / 1000
        target = -((self.spin_index + frac) * step) % 360
        turns = 5 + secrets.randbelow(3)
        self.delta = turns * 360 + (target - self.startangle) % 360
        self.prev_sector = None
        self.last_tick_at = 0
        self.frame()

    def frame(self):
        now = time.perf_counter()
        t = min(1, (now - self.started) / (self.duration / 1000))
        ease = 1 - (1 - t) ** 4
        self.angle = (self.startangle + self.delta * ease) % 360
        sector = int(-self.angle % 360 // (360 / len(self.spin_items)))
        if sector != self.prev_sector:
            self.pointer_kick_at = now
            self.pointer_direction = 1
            crossed = self.prev_sector is not None
            if crossed and self.sound.get() and winsound and (now - self.last_tick_at >= 0.028):
                winsound.PlaySound(self.tickfile, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                self.last_tick_at = now
        self.prev_sector = sector
        self.draw()
        if t < 1:
            elapsed = time.perf_counter() - now
            self.r.after(max(1, round((self.frame_period - elapsed) * 1000)), self.frame)
        else:
            idx = self.spin_index
            winner = self.spin_items[idx]
            self.result_state = 'winner'
            self.result.config(text='✦   ' + winner + '   ✦', fg=TXT)
            self.spinning = False
            self.text.config(state='normal')
            from datetime import datetime
            stamp = datetime.now().strftime('%d/%m %H:%M:%S')
            row = f'{stamp}   ·   {winner}'
            self.history.insert(0, row)
            self.history = self.history[:100]
            self.history_box.insert(0, row)
            self.r.after_idle(self.refresh_scrollbars)
            if self.history_box.size() > 100:
                self.history_box.delete(100, tk.END)
            if self.remove_on_spin:
                self.save_action()
                self.removed.append(winner)
                del self.items[idx]
                self.text.delete('1.0', 'end')
                self.text.insert('1.0', '\n'.join(self.items))
                self.restore.config(state='normal')
                self.sync()
                if self.history_job:
                    self.r.after_cancel(self.history_job)
                    self.history_job = None
                self.record_list_snapshot()
            else:
                self.spinbtn.config(state='normal' if len(self.items) > 1 else 'disabled')
            if self.sound.get():
                self.play_result()
            self.update_list_nav()
            self.save_items()
            self.start_result_glow()

if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
