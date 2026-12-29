"""Prayer Lock: warns you, then hibernates the laptop at prayer time (Windows).

Test safely:  python prayer_lock.py --test   (never really hibernates)
Real hibernate: python prayer_lock.py --test-real  (short timings, save your work)
Run for real: pythonw prayer_lock.py   (add --startup to start minimised)
"""
import json
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import webview

# ---------- settings ----------
CITY, COUNTRY = "New York", "US"
AUTO_LOCATION = False          # True = guess the city from your internet connection
WARNINGS = [10 * 60, 3 * 60]   # seconds before athan
LOCK = 15 * 60                 # seconds the laptop stays unusable after athan
GRACE = 5                      # seconds the black screen shows before hibernating
UAE_METHOD = 16                # AlAdhan "Dubai" calculation method
OFFSETS = {"Fajr": 0, "Dhuhr": 0, "Asr": 0, "Maghrib": 0, "Isha": 0}  # minutes, to match Awqaf
# ------------------------------

PRETEND = "--test" in sys.argv
TEST = PRETEND or "--test-real" in sys.argv
if TEST:
    WARNINGS, LOCK, GRACE = [20, 10], 45, 5

CACHE = Path.home() / ".prayer_lock_cache.json"
# inside the .exe, bundled files are unpacked to sys._MEIPASS
UI = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "ui.html"

# one Quran verse per day
VERSES = [
    "﴿ إِنَّ الصَّلَاةَ تَنْهَىٰ عَنِ الْفَحْشَاءِ وَالْمُنكَرِ ﴾  [سورة العنكبوت: 45]",
    "﴿ إِنَّ الصَّلَاةَ كَانَتْ عَلَى الْمُؤْمِنِينَ كِتَابًا مَّوْقُوتًا ﴾  [سورة النساء: 103]",
    "﴿ حَافِظُوا عَلَى الصَّلَوَاتِ وَالصَّلَاةِ الْوُسْطَىٰ وَقُومُوا لِلَّهِ قَانِتِينَ ﴾  [سورة البقرة: 238]",
    "﴿ وَأَقِمِ الصَّلَاةَ لِذِكْرِي ﴾  [سورة طه: 14]",
    "﴿ وَاسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ ﴾  [سورة البقرة: 45]",
    "﴿ قَدْ أَفْلَحَ الْمُؤْمِنُونَ ۝ الَّذِينَ هُمْ فِي صَلَاتِهِمْ خَاشِعُونَ ﴾  [سورة المؤمنون: 1-2]",
    "﴿ أَلَا بِذِكْرِ اللَّهِ تَطْمَئِنُّ الْقُلُوبُ ﴾  [سورة الرعد: 28]",
]


def work_area():
    """Bottom-right corner of the screen, not counting the taskbar."""
    import ctypes
    from ctypes import wintypes
    rect = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0)
    return rect.right, rect.bottom


def get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "prayer-lock"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def load_cache():
    try:
        return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}


def parse_month(data):
    """API month -> {"YYYY-MM-DD": {prayer: "HH:MM"}}"""
    days = {}
    for day in data:
        date = datetime.strptime(day["date"]["gregorian"]["date"], "%d-%m-%Y")
        days[date.strftime("%Y-%m-%d")] = {p: day["timings"][p][:5] for p in OFFSETS}
    return days


def refresh(cache):
    """Download this month and next month, so it keeps working offline."""
    city, country = CITY, COUNTRY
    if AUTO_LOCATION:
        try:
            found = get_json("https://ipapi.co/json/")
            city, country = found["city"], found["country_code"]
        except Exception:
            city, country = cache.get("place", [CITY, COUNTRY])

    # don't mix times from two different cities
    days = dict(cache.get("days", {})) if cache.get("place") == [city, country] else {}

    today = datetime.now()
    for date in (today, today.replace(day=1) + timedelta(days=32)):
        query = {"city": city, "country": country}
        if country == "AE":
            query["method"] = UAE_METHOD
        url = (f"https://api.aladhan.com/v1/calendarByCity/{date.year}/{date.month}?"
               + urllib.parse.urlencode(query))
        days.update(parse_month(get_json(url)["data"]))

    new = {"place": [city, country], "days": days}
    CACHE.write_text(json.dumps(new))
    return new


class Reminder:
    """The arch-shaped reminder, drawn as a plain Windows window.

    The arch is a picture stored in ui.html. Its pure green pixels are see-through,
    which the web-page windows cannot do reliably.
    """

    def __init__(self, owner, art, on_click):
        import clr  # installed together with pywebview
        clr.AddReference("System.Drawing")
        clr.AddReference("System.Windows.Forms")
        from System import Action, Convert
        from System.Drawing import (Bitmap, Color, ContentAlignment, Font, FontStyle,
                                    GraphicsUnit, Point, Size)
        from System.IO import MemoryStream
        from System.Windows.Forms import (AutoScaleMode, Form, FormBorderStyle,
                                          FormStartPosition, ImageLayout, Label)
        self.owner, self.action, self.form = owner, Action, None

        def build():
            self.stream = MemoryStream(Convert.FromBase64String(art))
            picture = Bitmap(self.stream)
            width, height = picture.Width, picture.Height
            form = Form()
            form.AutoScaleMode = getattr(AutoScaleMode, "None")
            form.FormBorderStyle = getattr(FormBorderStyle, "None")
            form.StartPosition = FormStartPosition.Manual
            form.ShowInTaskbar = False
            form.TopMost = True
            form.ClientSize = Size(width, height)
            form.BackColor = form.TransparencyKey = Color.FromArgb(1, 254, 1)
            form.BackgroundImage = picture
            form.BackgroundImageLayout = getattr(ImageLayout, "None")
            right, bottom = work_area()
            form.Location = Point(right - width - 16, bottom - height - 16)

            def label(y, tall, size, color):
                text = Label()
                text.AutoSize = False
                text.Location = Point(30, y)
                text.Size = Size(width - 60, tall)
                text.TextAlign = ContentAlignment.MiddleCenter
                text.BackColor = Color.Transparent
                text.ForeColor = Color.FromArgb(*color)
                text.Font = Font("Georgia", float(size), FontStyle.Regular, GraphicsUnit.Pixel)
                form.Controls.Add(text)
                return text

            burgundy, brown = (132, 46, 67), (99, 61, 60)
            self.title = label(178, 30, 19, burgundy)
            self.hint = label(207, 18, 12, brown)
            self.time = label(225, 48, 38, burgundy)

            def clicked(sender, event):
                if 113 <= event.X <= 193 and 308 <= event.Y <= 342:  # "Got it"
                    on_click()

            form.MouseClick += clicked
            self.form = form
            form.Show()

        owner.Invoke(Action(build))

    def update(self, state):
        def apply():
            message = state["message"]
            self.title.Height = 80 if message else 30
            self.title.Text = message or f"{state['name']} is almost here!"
            self.hint.Visible = self.time.Visible = not message
            self.hint.Text = "Save your work and get ready."
            self.time.Text = f"{state['left'] // 60:02d}:{state['left'] % 60:02d}"

        if self.form is not None and not self.form.IsDisposed:
            self.owner.BeginInvoke(self.action(apply))

    def destroy(self):
        if self.form is not None and not self.form.IsDisposed:
            self.owner.BeginInvoke(self.action(self.form.Close))


class Api:
    """What the buttons and pages are allowed to call."""

    def __init__(self, app):
        self._app = app

    def state(self, view):
        return self._app.state(view)

    def hide(self):
        self._app.main.minimize()

    def quit(self):
        return self._app.quit()

    def close_note(self):
        self._app.close("note")

    def prepare(self):
        self._app.close("note")
        self._app.main.restore()


class PrayerLock:
    def __init__(self):
        self.page = UI.read_text(encoding="utf-8")
        self.api = Api(self)
        self.cache = load_cache()
        self.shown = set()
        self.windows = {}
        self.allowed_to_close = set()
        self.message = ""
        self.screen_athan = None
        self.screen_until = 0
        self.note_until = 0
        self.quiet_until = 0
        self.last_tick = time.time()
        self.next_refresh = 0
        self.stopped = False
        self.test_athan = datetime.now() + timedelta(seconds=30)
        self.main = self.open("main", "home", width=1060, height=620, frameless=True,
                              easy_drag=False, minimized="--startup" in sys.argv)

    def open(self, key, view, **options):
        window = webview.create_window("Prayer Lock", html=self.page.replace("__VIEW__", view),
                                       js_api=self.api, background_color="#F9EBDD", **options)
        # ignore Alt+F4 unless the app itself is closing the window
        window.events.closing += lambda: key in self.allowed_to_close
        self.windows[key] = window
        return window

    def close(self, key):
        window = self.windows.pop(key, None)
        if window:
            self.allowed_to_close.add(key)
            window.destroy()
            self.allowed_to_close.discard(key)

    def prayers(self):
        if TEST:
            return [("Test prayer", self.test_athan)]
        result = []
        # yesterday too, in case a lock window crosses midnight
        for back in (1, 0, -1):
            date = datetime.now() - timedelta(days=back)
            key = date.strftime("%Y-%m-%d")
            for name, clock in self.cache.get("days", {}).get(key, {}).items():
                athan = datetime.strptime(f"{key} {clock}", "%Y-%m-%d %H:%M")
                result.append((name, athan + timedelta(minutes=OFFSETS[name])))
        return result

    def update_times(self):
        try:
            self.cache = refresh(self.cache)
        except Exception as error:
            print("Could not update prayer times:", error)
            self.next_refresh = time.time() + 5 * 60

    def state(self, view):
        now = datetime.now()
        prayers = sorted((athan, name) for name, athan in self.prayers())
        upcoming = [p for p in prayers if p[0] > now]
        athan, name = upcoming[0] if upcoming else (now, "...")
        left = (athan - now).total_seconds()
        passed = [p[0] for p in prayers if p[0] <= now]
        total = (athan - passed[-1]).total_seconds() if passed else 3600
        progress = 100 * (1 - left / total) if total else 0
        if TEST and not upcoming:
            name = "Test finished"
        if view == "block" and self.screen_athan:
            start, name = self.screen_athan
            left = LOCK - (now - start).total_seconds()
            progress = 100 * (1 - left / LOCK)

        today = []
        for time_, prayer in prayers:
            if TEST or time_.date() == now.date():
                status = "done" if time_ <= now else "next" if time_ == athan else ""
                today.append({"name": prayer, "time": f"{time_:%H:%M}", "status": status})

        return {"name": name, "left": max(0, int(left)),
                "progress": max(0, min(100, progress)), "today": today,
                "city": self.cache.get("place", [CITY])[0], "message": self.message,
                "verse": VERSES[now.toordinal() % len(VERSES)]}

    def quit(self):
        now = datetime.now()
        if any(-LOCK < (a - now).total_seconds() <= max(WARNINGS) for _, a in self.prayers()):
            return "It's almost prayer time. You can't quit right now."
        self.stopped = True
        self.close("note")
        self.close("block")
        self.close("main")
        return ""

    def popup(self, message=""):
        """Reminder in the bottom-right corner."""
        self.close("note")
        self.message = message
        if sys.platform == "win32":
            try:
                art = self.page.split("<!--ARCH:")[1].split("-->")[0]
                note = Reminder(self.main.native, art, lambda: self.close("note"))
                note.update(self.state("note"))
                self.windows["note"] = note
            except Exception as error:
                print("Could not open the reminder:", error)
        else:
            self.open("note", "note", width=260, height=333, frameless=True, on_top=True)
        self.note_until = time.time() + 20
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)

    def black_screen(self, name, athan):
        self.screen_athan = (athan, name)
        self.close("note")
        self.open("block", "block", fullscreen=True, on_top=True)
        self.screen_until = time.time() + GRACE

    def hibernate(self):
        self.close("block")
        # short pause so it does not fire again while Windows is going to sleep
        self.quiet_until = time.time() + 15
        if PRETEND:
            self.popup("TEST: it would hibernate now")
            return
        result = subprocess.run(["shutdown", "/h"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode != 0:
            self.popup("Could not hibernate. Run 'powercfg /hibernate on' as admin.")

    def tick(self):
        if not TEST and time.time() >= self.next_refresh:
            self.next_refresh = time.time() + 60 * 60
            threading.Thread(target=self.update_times, daemon=True).start()

        # a gap between ticks means the laptop just woke up: lock again right away
        if time.time() - self.last_tick > 4:
            self.quiet_until = 0
        self.last_tick = time.time()

        if "block" in self.windows and time.time() >= self.screen_until:
            self.hibernate()
        if "note" in self.windows and time.time() >= self.note_until:
            self.close("note")
        note = self.windows.get("note")
        if isinstance(note, Reminder):
            note.update(self.state("note"))

        now = datetime.now()
        for name, athan in self.prayers():
            left = (athan - now).total_seconds()
            if -LOCK < left <= 0:
                if "block" not in self.windows and time.time() >= self.quiet_until:
                    self.black_screen(name, athan)
            elif 0 < left <= max(WARNINGS):
                # only the closest warning, so waking up late doesn't stack popups
                warning = min(w for w in WARNINGS if left <= w)
                if (athan, warning) not in self.shown:
                    self.shown.add((athan, warning))
                    self.popup()

    def loop(self):
        while not self.stopped:
            self.tick()
            time.sleep(0.5)

    def run(self):
        webview.start(self.loop)


if __name__ == "__main__":
    if sys.platform == "win32" and not TEST:
        # don't run two copies at once
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        mutex = kernel32.CreateMutexW(None, False, "PrayerLockApp")
        if ctypes.get_last_error() == 183:  # already running
            sys.exit()
    PrayerLock().run()
