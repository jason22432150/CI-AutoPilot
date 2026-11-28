"""Local desktop UI; one independent monitoring session per window."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
import webbrowser
from autopilot import GitHub, Gate, get_token, validate, parse_status, STOP

CONFIG = Path.home() / ".ci-autopilot.json"

class App:
    def __init__(self, root):
        self.root = root
        root.title("CI-AutoPilot")
        root.geometry("680x460")
        self.events = queue.Queue()
        self.cancel = None
        self.generation = 0
        self.ready = False
        self.url = ""
        self.fields = {}
        labels = [("repo", "GitHub owner/repo"), ("branch", "分支"),
                  ("ids", "Workflow ID（逗號分隔）"), ("url", "ChatGPT 對話網址")]
        try:
            data = json.loads(CONFIG.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        for row, (key, label) in enumerate(labels):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
            var = tk.StringVar(value=data.get(key, "main" if key == "branch" else ""))
            self.fields[key] = var
            ttk.Entry(frame, textvariable=var).grid(row=row, column=1, sticky="ew", pady=5)
        self.status = tk.StringVar(value="尚未開始監控")
        ttk.Label(frame, textvariable=self.status, wraplength=620).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=15)
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="w")
        ttk.Button(buttons, text="開始監控", command=self.start).pack(side="left")
        ttk.Button(buttons, text="停止", command=self.stop).pack(side="left", padx=8)
        self.next_button = ttk.Button(buttons, text="複製繼續並開啟對話",
                                      command=self.continue_chat, state="disabled")
        self.next_button.pack(side="left")
        ttk.Label(frame, text="貼上 AI 最後一行狀態標記（人工確認）").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(16, 4))
        self.marker = ttk.Entry(frame)
        self.marker.grid(row=7, column=0, columnspan=2, sticky="ew")
        ttk.Button(frame, text="確認 AI 狀態", command=self.apply_marker).grid(
            row=8, column=0, sticky="w", pady=8)
        self.log = tk.Text(frame, height=5, state="disabled")
        self.log.grid(row=9, column=0, columnspan=2, sticky="nsew")
        frame.rowconfigure(9, weight=1)
        root.after(200, self.drain)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def start(self):
        cfg = {k: v.get().strip() for k, v in self.fields.items()}
        try:
            ids = frozenset(int(i.strip()) for i in cfg["ids"].split(","))
            validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
            temp = CONFIG.with_suffix(".tmp")
            temp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(CONFIG)
        except (ValueError, OSError) as exc:
            messagebox.showerror("設定錯誤", str(exc))
            return
        self.stop()
        self.url = cfg["url"]
        self.cancel = threading.Event()
        self.status.set("查詢 GitHub Actions…")
        threading.Thread(target=self.worker,
                         args=(self.generation, self.cancel, cfg, ids), daemon=True).start()

    def worker(self, generation, cancel, cfg, ids):
        try:
            github = GitHub(get_token())
        except Exception as exc:
            self.events.put((generation, "error", str(exc)))
            return
        gate = Gate(ids)
        while not cancel.is_set():
            try:
                sha, runs = github.snapshot(cfg["repo"], cfg["branch"])
                selected = [r for r in runs if r.get("workflow_id") in ids]
                done = sum(r.get("status") == "completed" for r in selected)
                summary = f"{sha[:8]}：{done}/{len(selected)} 次 CI 完成；指定 {len(ids)} 個 Workflow"
                ready = gate.observe(sha, runs)
                if ready:
                    summary += "；所有指定 CI 完成"
                self.events.put((generation, "ready" if ready else "poll", summary))
                if ready:
                    return
            except Exception as exc:
                gate.candidate = None
                self.events.put((generation, "error", str(exc)))
                return
            cancel.wait(30)

    def drain(self):
        while True:
            try:
                generation, kind, text = self.events.get_nowait()
            except queue.Empty:
                break
            if generation != self.generation:
                continue
            self.status.set(text)
            self.log.configure(state="normal")
            self.log.insert("end", text + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")
            if kind == "ready":
                self.ready = True
                self.next_button.configure(state="normal")
                self.root.bell()
            elif kind == "error":
                self.stop()
                self.status.set("已暫停：" + text)
        self.root.after(200, self.drain)

    def stop(self):
        if self.cancel:
            self.cancel.set()
        self.generation += 1
        self.ready = False
        self.next_button.configure(state="disabled")
        self.status.set("已停止")

    def continue_chat(self):
        if not self.ready:
            return
        self.ready = False
        self.next_button.configure(state="disabled")
        self.root.clipboard_clear()
        self.root.clipboard_append("繼續下一步")
        webbrowser.open(self.url)
        self.status.set("已複製訊息；請在指定對話確認並送出")

    def apply_marker(self):
        tag = parse_status(self.marker.get())
        if tag in STOP or tag is None:
            self.stop()
            self.status.set("已停止：" + (tag or "無法辨識 AI 狀態"))
        elif tag == "WAIT_CI":
            self.start()
        else:
            self.stop()
            self.status.set("AI 可繼續；請確認對話後手動續接")

    def close(self):
        self.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
