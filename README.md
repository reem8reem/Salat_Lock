# Prayer Lock

A Windows app that reminds you before each prayer, then hibernates your laptop at athan so you stop working and go pray. Your open files and apps are kept.

## Features

- Daily prayer times from the [AlAdhan API](https://aladhan.com/), saved for offline use (Sharjah by default)
- Reminders 10 and 3 minutes before athan, with sound
- Full-screen prayer screen, then hibernation
- Turning the laptop back on within 15 minutes of athan hibernates it again

## Run it

Needs Windows and Python.

```
py -m pip install pywebview
py prayer_lock.py --test        # safe demo, never hibernates
py prayer_lock.py --test-real   # short demo that really hibernates
py prayer_lock.py               # normal use
```

Enable hibernation once, in an administrator terminal: `powercfg /hibernate on`

## Build the .exe

```
py -m pip install pyinstaller
py -m PyInstaller --onefile --noconsole --name PrayerLock --add-data "ui.html;." prayer_lock.py
```

## Settings

At the top of `prayer_lock.py`: city, automatic location, warning times, lock duration, and minute offsets to match your local timetable. Rebuild the `.exe` after changing them.

## Limits

This is a self-discipline tool, not a security lock. It can be bypassed, for example through Safe Mode or by uninstalling it.

## Credits

Built with [pywebview](https://pywebview.flowrl.com/). Fonts (SIL Open Font License): Allura, Cormorant Garamond, Nunito Sans, Aref Ruqaa, Tajawal.
