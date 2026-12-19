"""
Frontend: a Tk window that lists the games found in the ROMs directory and
runs them.

Each game runs in its own process (`xpire run ...`): Tk and pygame cannot
share a process on macOS. The list comes from xpire.games, which is tested;
this module only builds and wires the widgets and is checked by hand.
"""

import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
from typing import List, Optional

from xpire import settings
from xpire.games import FoundGame, find_games, run_command

POLL_MS = 300
BACKGROUND = "#202020"
PANEL = "#2a2a2a"
FOREGROUND = "#e6e6e6"
DIM = "#8a8a8a"
ACCENT = "#5dd62c"
SELECTED = "#3a3a3a"
ERROR = "#e5484d"
FONT = ("Menlo", 13)
TITLE_FONT = ("Menlo", 18, "bold")

# The README screenshots, when running from a checkout of the repository.
SCREENSHOTS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screenshots"
)
HELP = "Enter or double-click: play · F5: reload the list · Esc: quit"


def shown_path(path: str) -> str:
    """The path relative to the current directory if it is inside it."""
    absolute = os.path.abspath(path)
    relative = os.path.relpath(absolute)
    return absolute if relative.startswith("..") else relative


class Frontend:
    def __init__(self, root: tk.Tk, roms: str):
        self.root = root
        self.roms = roms
        self.games: List[FoundGame] = []
        self.process: Optional[subprocess.Popen] = None
        self.running: Optional[FoundGame] = None
        self.errors = None
        self.preview_image = None
        self.sound = tk.BooleanVar(value=True)
        self.debug = tk.BooleanVar(value=False)
        self.fullscreen = tk.BooleanVar(value=False)
        self.scanlines = tk.BooleanVar(value=False)
        self.settings = settings.load()
        self.scale = tk.StringVar(value=f"x{self.settings['scale']}")

        root.title("xpire")
        root.configure(background=BACKGROUND)
        root.geometry("1000x640")
        root.minsize(820, 600)
        self._style()
        self._build()
        root.bind("<Return>", lambda event: self.play())
        root.bind("<F5>", lambda event: self.reload())
        root.bind("<Escape>", lambda event: self.quit())
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.reload()
        self.poll_id = root.after(POLL_MS, self.poll)

    def _style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=FOREGROUND,
            font=FONT,
            rowheight=28,
            borderwidth=0,
        )
        style.map(
            "Treeview",
            background=[("selected", SELECTED)],
            foreground=[("selected", ACCENT)],
        )
        style.configure(
            "Treeview.Heading",
            background=BACKGROUND,
            foreground=DIM,
            font=FONT,
            relief="flat",
        )
        style.map("Treeview.Heading", background=[("active", BACKGROUND)])
        style.configure(
            "TCombobox",
            fieldbackground=PANEL,
            background=SELECTED,
            foreground=FOREGROUND,
            arrowcolor=FOREGROUND,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL)],
            foreground=[("readonly", FOREGROUND)],
            selectbackground=[("readonly", PANEL)],
            selectforeground=[("readonly", FOREGROUND)],
        )
        self.root.option_add("*TCombobox*Listbox.background", PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", FOREGROUND)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SELECTED)
        self.root.option_add("*TCombobox*Listbox.selectForeground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.font", FONT)

    def _label(self, parent, text="", **options) -> tk.Label:
        options.setdefault("font", FONT)
        options.setdefault("fg", FOREGROUND)
        return tk.Label(parent, text=text, bg=BACKGROUND, anchor="w", **options)

    def _check(self, parent, text: str, variable: tk.BooleanVar) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent,
            text=text,
            variable=variable,
            font=FONT,
            bg=BACKGROUND,
            fg=FOREGROUND,
            selectcolor=PANEL,
            activebackground=BACKGROUND,
            activeforeground=FOREGROUND,
            highlightthickness=0,
        )

    def _build(self) -> None:
        root = self.root
        header = tk.Frame(root, bg=BACKGROUND)
        header.pack(fill="x", padx=16, pady=(14, 6))
        self._label(header, "xpire", font=TITLE_FONT, fg=ACCENT).pack(side="left")
        self.roms_label = self._label(header, fg=DIM)
        self.roms_label.pack(side="left", padx=16)

        # Packed before the body, so that they keep their room at the bottom.
        self.status = self._label(root)
        self.status.pack(side="bottom", fill="x", padx=16, pady=(0, 12))
        self._label(root, HELP, fg=DIM).pack(side="bottom", fill="x", padx=16)

        # A row of their own, under the list and the preview, so that the
        # options never squeeze the preview.
        controls = tk.Frame(root, bg=BACKGROUND)
        controls.pack(side="bottom", fill="x", padx=16, pady=(4, 8))
        self.play_button = tk.Button(
            controls, text="Play", font=FONT, width=10, command=self.play
        )
        self.play_button.pack(side="left")
        tk.Button(
            controls, text="Reload", font=FONT, width=10, command=self.reload
        ).pack(side="left", padx=8)
        self._label(controls, "Size", fg=DIM).pack(side="left", padx=(8, 4))
        scale = ttk.Combobox(
            controls,
            textvariable=self.scale,
            values=[f"x{value}" for value in settings.SCALES],
            state="readonly",
            width=3,
            font=FONT,
        )
        scale.pack(side="left")
        scale.bind("<<ComboboxSelected>>", lambda event: self.save_scale())
        self._check(controls, "Sound", self.sound).pack(side="left", padx=8)
        self._check(controls, "Full screen", self.fullscreen).pack(side="left")
        self._check(controls, "Scanlines", self.scanlines).pack(side="left", padx=8)
        self._check(controls, "Debugger", self.debug).pack(side="left", padx=8)

        body = tk.Frame(root, bg=BACKGROUND)
        body.pack(fill="both", expand=True, padx=16, pady=6)

        left = tk.Frame(body, bg=BACKGROUND)
        left.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(
            left, columns=("machine", "color", "folder"), selectmode="browse"
        )
        self.tree.heading("#0", text="Game", anchor="w")
        self.tree.heading("machine", text="Machine", anchor="w")
        self.tree.heading("color", text="Color", anchor="w")
        self.tree.heading("folder", text="Folder", anchor="w")
        self.tree.column("#0", width=300, stretch=True)
        self.tree.column("machine", width=100, stretch=False)
        self.tree.column("color", width=60, stretch=False)
        self.tree.column("folder", width=130, stretch=False)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.show_preview())
        self.tree.bind("<Double-1>", lambda event: self.play())

        right = tk.Frame(body, bg=BACKGROUND, width=300)
        right.pack(side="left", fill="y", padx=(16, 0))
        right.pack_propagate(False)
        self.preview = tk.Label(right, bg=BACKGROUND)
        self.preview.pack(anchor="n")
        self.preview_caption = self._label(
            right, fg=DIM, justify="left", wraplength=290
        )
        self.preview_caption.pack(anchor="w", pady=(8, 0))

    def reload(self) -> None:
        """Read the ROMs directory again."""
        self.games = find_games(self.roms)
        self.tree.delete(*self.tree.get_children())
        for index, found in enumerate(self.games):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                text=f" {found.game.title}",
                values=(
                    found.game.machine,
                    "yes" if found.color else "no",
                    os.path.basename(found.directory),
                ),
            )
        self.roms_label.configure(text=shown_path(self.roms))
        if self.games:
            self.tree.selection_set("0")
            self.tree.focus("0")
            self.tree.focus_set()
            if self.running is None:
                self.set_status(f"{len(self.games)} games found.")
        else:
            self.set_status(
                f"No games found in {shown_path(self.roms)}: put each game "
                "in its own folder (see the README, Supported games).",
                ERROR,
            )
        self.show_preview()

    def selected(self) -> Optional[FoundGame]:
        selection = self.tree.selection()
        return self.games[int(selection[0])] if selection else None

    def show_preview(self) -> None:
        found = self.selected()
        self.preview_image = None
        caption = ""
        if found is not None:
            path = os.path.join(SCREENSHOTS, f"{found.game.id}-attract.png")
            if os.path.isfile(path):
                image = tk.PhotoImage(file=path)
                # 448x512 screenshots: shown at half size.
                self.preview_image = (
                    image.subsample(2) if image.width() > 300 else image
                )
            caption = f"{found.game.title}\n{found.path}"
        self.preview.configure(image=self.preview_image or "")
        self.preview_caption.configure(text=caption)

    def play(self) -> None:
        found = self.selected()
        if found is None:
            return
        if self.process is not None:
            self.set_status(
                f"{self.running.game.title} is running: close it first.", ERROR
            )
            return
        self.errors = tempfile.TemporaryFile()
        self.process = subprocess.Popen(
            run_command(
                found,
                sound=self.sound.get(),
                debug=self.debug.get(),
                fullscreen=self.fullscreen.get(),
                scale=self.settings["scale"],
                scanlines=self.scanlines.get(),
            ),
            stdout=subprocess.DEVNULL,
            stderr=self.errors,
        )
        self.running = found
        self.play_button.configure(state="disabled")
        self.set_status(f"Running {found.game.title}…", ACCENT)

    def save_scale(self) -> None:
        """Remember the size of the window for the next runs."""
        self.settings["scale"] = int(self.scale.get().lstrip("x"))
        try:
            settings.save(self.settings)
        except OSError as error:
            self.set_status(f"Could not save the settings: {error}", ERROR)
        self.tree.focus_set()  # Enter plays again

    def poll(self) -> None:
        """Notice when the running game is closed."""
        if self.process is not None and self.process.poll() is not None:
            code = self.process.returncode
            title = self.running.game.title
            self.process = None
            self.running = None
            self.play_button.configure(state="normal")
            if code == 0:
                self.set_status(f"{title} closed.")
            else:
                self.errors.seek(0)
                lines = self.errors.read().decode(errors="replace").strip().splitlines()
                detail = lines[-1] if lines else f"exit code {code}"
                self.set_status(f"{title} stopped: {detail}", ERROR)
            self.errors.close()
        self.poll_id = self.root.after(POLL_MS, self.poll)

    def set_status(self, text: str, color: str = FOREGROUND) -> None:
        self.status.configure(text=text, fg=color)

    def quit(self) -> None:
        self.root.after_cancel(self.poll_id)
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
        self.root.destroy()


def main(roms: str) -> None:
    if tk.TkVersion < 8.6:
        # e.g. the Python 3.9 bundled with Xcode on macOS (Tk 8.5): its
        # windows show the buttons but leave labels and lists blank.
        print(
            f"Warning: Tk {tk.TkVersion} is too old for the frontend; "
            "use a Python with Tk 8.6 or newer.",
            file=sys.stderr,
        )
    root = tk.Tk()
    Frontend(root, roms)
    root.mainloop()
