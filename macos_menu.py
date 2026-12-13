"""Palette-painted Tk menu controls for macOS Aqua.

Native Aqua buttons can ignore Tk's requested background, making pale text
unreadable. Canvas drawing avoids the platform's native button styling.
"""
import tkinter as tk


class PaletteButton(tk.Canvas):
    """A focusable, single-action button with explicit background/text colors."""

    def __init__(self, master, *, font, text="", command=None, anchor="center",
                 padx=10, pady=0, cursor="hand2", takefocus=True,
                 relief="flat", borderwidth=0, highlightthickness=0, **kwargs):
        self._font = font
        self._caption = text
        self._command = command
        self._anchor = anchor
        self._padx, self._pady = padx, pady
        self._colors = dict(background="#213845", foreground="#f3f7fa",
                            activebackground="#345364", activeforeground="#f3f7fa",
                            highlightbackground="#172630", highlightcolor="#f3f7fa")
        self._hover = self._pressed = self._focused = False
        super().__init__(master, cursor=cursor, takefocus=takefocus,
                         borderwidth=0, highlightthickness=0, **kwargs)
        self.bind("<Configure>", self._paint)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", self._focus_in)
        self.bind("<FocusOut>", self._focus_out)
        self.bind("<space>", self._key_activate)
        self.bind("<Return>", self._key_activate)
        self.sync_size()

    def sync_size(self):
        width = max(1, self._font.measure(self._caption) + 2*self._padx)
        height = max(1, self._font.metrics("linespace") + 2*self._pady)
        super().configure(width=width, height=height)
        self._paint()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, str) or (cnf is None and not kwargs):
            return super().configure(cnf, **kwargs)
        options = dict(cnf or {})
        options.update(kwargs)
        resize = False
        for key, attr in (("text", "_caption"), ("command", "_command"),
                          ("padx", "_padx"), ("pady", "_pady"), ("anchor", "_anchor")):
            if key in options:
                setattr(self, attr, options.pop(key))
                resize = resize or key != "command"
        for key in self._colors:
            if key in options:
                self._colors[key] = options.pop(key)
        if options:
            super().configure(**options)
        if resize:
            self.sync_size()
        else:
            self._paint()

    config = configure

    def _paint(self, _event=None):
        active = self._hover or self._pressed
        bg = self._colors["activebackground" if active else "background"]
        fg = self._colors["activeforeground" if active else "foreground"]
        super().configure(background=bg)
        w = max(self.winfo_width(), 1)
        h = max(self.winfo_height(), 1)
        self.delete("paint")
        self.create_rectangle(0, 0, w, h, fill=bg, outline="", tags="paint")
        if self._focused and w > 4 and h > 4:
            self.create_rectangle(1, 1, w-2, h-2, outline=self._colors["highlightcolor"],
                                  dash=(2, 2), tags="paint")
        x = self._padx if self._anchor == "w" else w/2
        self.create_text(x, h/2, text=self._caption, fill=fg, font=self._font,
                         anchor=self._anchor, tags=("paint", "caption"))

    def invoke(self):
        if self._command is not None:
            return self._command()

    def _enter(self, _event):
        self._hover = True
        self._paint()

    def _leave(self, _event):
        self._hover = False
        self._paint()

    def _press(self, _event):
        self.focus_set()
        self._pressed = True
        self._paint()

    def _release(self, event):
        invoke = self._pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self._pressed = False
        self._paint()
        if invoke:
            self.invoke()

    def _focus_in(self, _event):
        self._focused = True
        self._paint()

    def _focus_out(self, _event):
        self._focused = self._pressed = False
        self._paint()

    def _key_activate(self, _event):
        self.invoke()
        return "break"


def smoke_test(root):
    """Check actual canvas paint options, sizing and invocation in both palettes."""
    import tkinter.font as tkfont
    called = []
    font = tkfont.Font(root=root, family="Helvetica", size=-13)
    button = PaletteButton(root, font=font, text="MENU ▾", command=lambda: called.append(True))
    button.pack()
    root.update_idletasks()
    for bg, fg, active in (("#213845", "#f3f7fa", "#345364"),
                           ("#e8f0f4", "#19313c", "#d5e4e9")):
        button._hover = button._pressed = False
        button.configure(background=bg, foreground=fg, activebackground=active, activeforeground=fg)
        assert button.cget("background") == bg
        assert button.itemcget("caption", "fill") == fg
        button._enter(None)
        assert button.cget("background") == active
        button._leave(None)
        button.invoke()
    before = button.winfo_reqwidth()
    font.configure(size=-24)
    button.sync_size()
    root.update_idletasks()
    assert button.winfo_reqwidth() > before
    assert called == [True, True]
    button.destroy()
