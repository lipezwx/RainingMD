"""Raining Md - a calm Markdown editor in the Raining Company palette.

Package layout
    theme     palette, contrast, shape tokens, fonts, stylesheets, easing
    motion    small animation helpers: fades, toasts, crossfades
    chrome    frameless rounded windows, buttons, dialogs, title bar, the dock
    editor    Markdown colouring, smart editing, focus mode, outline, find bar
    render    Markdown -> HTML -> laid-out page off the GUI thread; exports
    radio     lofi and video game music in the dock (online only after a press)
    session   preferences, recent files and crash-safe drafts
    welcome   the hand-written start-up flourish
    window    the main window that ties it together
    app       QApplication subclass and main()
"""
APP_NAME = "Raining Md"
ORG_NAME = "Raining Company"
APP_VERSION = "1.4.0"
APP_ID = "raining-md"
# Desktop file, icon and AppStream ID on Linux (Flathub needs them to match).
DESKTOP_ID = "io.github.lipezwx.RainingMD"
HOMEPAGE = "https://github.com/lipezwx/RainingMD"
SUPPORT_URL = "https://raining-comp.vercel.app"  # pay what you want (also in .github/FUNDING.yml)
