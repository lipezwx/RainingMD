"""Raining Md - a calm Markdown editor in the Raining Company palette.

Package layout
    theme     palette, fonts, stylesheets, easing
    motion    small animation helpers: fades, toasts, crossfades
    chrome    frameless rounded window parts, buttons, dialogs, title bar
    editor    Markdown colouring, smart editing, focus mode, find bar
    links     which notes connect, and how (no Qt)
    nexus     the picture of those connections
    render    Markdown -> HTML -> QTextDocument, built off the GUI thread
    session   recent files and crash-safe drafts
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
