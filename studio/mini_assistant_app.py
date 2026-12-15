"""#335 미니비서 1호기 — tkinter 창. 실행: pythonw -m studio.mini_assistant_app"""
from __future__ import annotations

import queue
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studio import mini_assistant as ma
from studio import publish_mini as pm

BG, PANEL, FG, ACC = "#1e1f24", "#2a2c33", "#e6e6e6", "#6aa9ff"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("미니비서 1호기")
        root.geometry("1100x680")
        root.configure(bg=BG)
        d = ma.app_dir()
        self.history = ma.History(d / "history.json")
        self.tasks = ma.TaskList(d / "tasks.json")
        self.history.load()
        self.tasks.load()
        self.events: queue.Queue = queue.Queue()
        self.assistant = ma.Assistant(self.history, self.tasks, self.events)
        self._build()
        for m in self.history.items:
            self._append(m["role"], m["text"])
        self._refresh_tasks()
        self._refresh_queue()
        self.root.after(150, self._poll)
        self.root.after(10000, self._tick_queue)
        root.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("TCombobox", fieldbackground=PANEL, foreground=FG)
        left, right = ttk.Frame(self.root), ttk.Frame(self.root)
        left.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        right.pack(side="right", fill="y", padx=8, pady=8)
        top = ttk.Frame(left)
        top.pack(fill="x")
        ttk.Label(top, text="엔진").pack(side="left")
        self.engine = tk.StringVar(value=ma.engine_values()[0])
        cb = ttk.Combobox(top, textvariable=self.engine, state="readonly", width=24,
                          values=ma.engine_values())
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", self._on_engine)
        ttk.Label(top, text="파일·코드 작업은 '/작업 ' 로 시작").pack(side="right")
        self.chat = tk.Text(left, bg=PANEL, fg=FG, wrap="word", state="disabled", relief="flat",
                            font=("Malgun Gothic", 10), insertbackground=FG)
        self.chat.pack(fill="both", expand=True, pady=6)
        self.chat.tag_config("user", foreground=ACC)
        self.chat.tag_config("assistant", foreground=FG)
        self.chat.tag_config("log", foreground="#888")
        bot = ttk.Frame(left)
        bot.pack(fill="x")
        self.entry = tk.Text(bot, height=3, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                             font=("Malgun Gothic", 10))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self._on_enter)
        ttk.Button(bot, text="보내기", command=self._send).pack(side="left", padx=4)
        ttk.Label(right, text="작업 현황 (더블클릭=완료 체크)").pack(anchor="w")
        self.lst = tk.Listbox(right, width=48, height=20, bg=PANEL, fg=FG, relief="flat",
                              selectbackground=ACC, font=("Malgun Gothic", 10), activestyle="none")
        self.lst.pack(fill="y", expand=True)
        self.lst.bind("<Double-Button-1>", self._on_check)
        self.note = ttk.Label(right, text="", wraplength=340)
        self.note.pack(anchor="w", pady=2)
        self.lst.bind("<<ListboxSelect>>", self._on_select)
        ttk.Label(right, text="queue/state.json (읽기 전용)").pack(anchor="w", pady=(8, 0))
        self.qbox = tk.Label(right, bg=PANEL, fg=FG, justify="left", anchor="nw", width=48, height=10,
                             font=("Malgun Gothic", 9), wraplength=340)
        self.qbox.pack(fill="x")
        self.pbox = tk.Label(right, bg=PANEL, fg=FG, justify="left", anchor="nw", width=48, height=4, font=("Malgun Gothic", 9))
        self.pbox.pack(fill="x", pady=(6, 0))

    def _on_engine(self, _e=None):
        rev = {v: k for k, v in ma.engine_labels().items()}
        self.assistant.engine = rev.get(self.engine.get(), ma.ENGINE_AUTO)

    def _on_enter(self, e):
        if e.state & 0x1:      # Shift+Enter 는 줄바꿈
            return None
        self._send()
        return "break"

    def _send(self):
        text = self.entry.get("1.0", "end").strip()
        if not text:
            return
        self.entry.delete("1.0", "end")
        self._append("user", text)
        self.assistant.submit(text)
        self._refresh_tasks()

    def _append(self, role: str, text: str):
        self.chat.config(state="normal")
        who = {"user": "나", "assistant": "비서", "log": "·"}.get(role, role)
        self.chat.insert("end", f"{who}: {text}\n\n", role)
        self.chat.config(state="disabled")
        self.chat.see("end")

    def _refresh_tasks(self):
        self.lst.delete(0, "end")
        for t in self.tasks.tasks:
            self.lst.insert("end", self.tasks.label(t))
        self.tasks.save()

    def _sel(self):
        s = self.lst.curselection()
        return self.tasks.tasks[s[0]] if s else None

    def _on_check(self, _e=None):
        t = self._sel()
        if t:
            self.tasks.toggle_check(t["id"])
            self._refresh_tasks()

    def _on_select(self, _e=None):
        t = self._sel()
        self.note.config(text=t["note"] if t else "")

    def _refresh_queue(self):
        self.pbox.config(text=pm.publish_summary())
        q = ma.read_queue_state()
        if not q["ok"]:
            self.qbox.config(text=q["error"])
            return
        c = " · ".join(f"{k} {v}" for k, v in sorted(q["counts"].items()))
        act = "\n".join(f"⏳ {n}" for n in q["active"]) or "진행 중 없음"
        rec = "\n".join(f"· {n} [{s}]" for n, s in q["recent"])
        self.qbox.config(text=f"{c}\n\n{act}\n\n최근\n{rec}")

    def _tick_queue(self):
        self._refresh_queue()
        self.root.after(10000, self._tick_queue)

    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                if ev["kind"] == "chat":
                    self._append("assistant", ev["text"])
                elif ev["kind"] == "log":
                    self._append("log", ev["text"])
                elif ev["kind"] == "task":
                    self._refresh_tasks()
        except queue.Empty:
            pass
        self.root.after(150, self._poll)

    def _close(self):
        self.history.save()
        self.tasks.save()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
