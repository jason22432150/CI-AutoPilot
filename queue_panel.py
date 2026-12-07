"""Local queue manager. No dispatch, recovery or remote actions."""
import sqlite3
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox

from queue_schema import QueueMigrationError


class QueuePanel:
    def __init__(self, parent, queue):
        self.queue = queue
        self.window = tk.Toplevel(parent)
        self.window.title("本機智慧佇列（不派發）")
        self.window.transient(parent.winfo_toplevel())
        self.status = tk.StringVar(master=self.window)
        ttk.Label(self.window, textvariable=self.status).pack(anchor="w", padx=8)
        self.view = ttk.Treeview(self.window, columns=("prompt", "state", "priority", "trigger"),
                                 show="headings", selectmode="browse")
        for col, label, width in (("prompt", "訊息", 260), ("state", "狀態", 130),
                                  ("priority", "優先級", 70), ("trigger", "條件", 130)):
            self.view.heading(col, text=label)
            self.view.column(col, width=width)
        self.view.pack(fill="both", expand=True, padx=8, pady=8)
        bar = ttk.Frame(self.window)
        bar.pack(fill="x", padx=8, pady=8)
        self.buttons = {}
        self.rows = []
        self.paused = False
        for label, command in (("新增", self.add), ("編輯", self.edit),
                               ("取消", self.cancel), ("刪除", self.delete), ("清除等待", self.clear),
                               ("上移", lambda: self.move(-1)),
                               ("下移", lambda: self.move(1)), ("暫停", queue.pause),
                               ("恢復", queue.resume), ("重新整理", lambda: None)):
            button = ttk.Button(bar, text=label, command=lambda fn=command: self.run(fn))
            button.pack(side="left")
            self.buttons[label] = button
        self.view.bind("<<TreeviewSelect>>", self.sync_buttons)
        try:
            self.refresh()
        except Exception:
            self.window.destroy()
            raise

    def refresh(self):
        rows = self.queue.details()
        paused = self.queue.is_paused()
        selection = self.view.selection()
        self.rows = rows
        self.paused = paused
        for item in self.view.get_children():
            self.view.delete(item)
        for item in rows:
            self.view.insert("", "end", iid=item.item_id,
                             values=(item.prompt, item.state, item.priority, item.trigger_kind))
        if selection and self.view.exists(selection[0]):
            self.view.selection_set(selection[0])
        self.status.set("已暫停" if paused else "未暫停（僅本機管理，不會發送）")
        self.buttons["新增"].configure(state="normal")
        self.sync_buttons()

    def sync_buttons(self, event=None):
        ids = [row.item_id for row in self.rows if row.state == "pending"]
        selected = self.view.selection()
        index = ids.index(selected[0]) if selected and selected[0] in ids else -1
        states = {"編輯": index >= 0, "取消": index >= 0, "刪除": index >= 0,
                  "上移": index > 0, "下移": 0 <= index < len(ids) - 1,
                  "清除等待": bool(ids), "暫停": not self.paused, "恢復": self.paused}
        for label, enabled in states.items():
            self.buttons[label].configure(state="normal" if enabled else "disabled")

    def run(self, action):
        try:
            action()
            self.refresh()
        except (ValueError, sqlite3.Error, QueueMigrationError) as exc:
            for label, button in self.buttons.items():
                if label != "重新整理":
                    button.configure(state="disabled")
            self.status.set("操作失敗；請重新整理")
            messagebox.showerror("佇列操作失敗", str(exc), parent=self.window)

    def selected(self):
        ids = self.view.selection()
        if not ids:
            raise ValueError("請選擇項目")
        return ids[0]

    def add(self):
        prompt = simpledialog.askstring("新增訊息", "訊息內容", parent=self.window)
        if prompt is None:
            return
        priority = simpledialog.askinteger("優先級", "-100 至 100", initialvalue=0,
                                           minvalue=-100, maxvalue=100, parent=self.window)
        if priority is not None:
            self.queue.enqueue(prompt, priority=priority)

    def edit(self):
        item = self.selected()
        prompt = simpledialog.askstring("編輯訊息", "訊息內容", parent=self.window)
        if prompt is not None:
            self.queue.edit(item, prompt)

    def cancel(self):
        item = self.selected()
        if messagebox.askyesno("取消項目", "僅取消本機待執行項目？", parent=self.window):
            self.queue.cancel(item)

    def delete(self):
        item = self.selected()
        if messagebox.askyesno("刪除項目", "永久刪除此本機待執行訊息？", parent=self.window):
            self.queue.delete(item)

    def clear(self):
        if messagebox.askyesno("清除等待", "將本專案所有待執行訊息標記取消？", parent=self.window):
            self.queue.clear_pending()

    def move(self, delta):
        item = self.selected()
        ids = [i.item_id for i in self.queue.details() if i.state == "pending"]
        if item not in ids:
            raise ValueError("僅可排序待執行項目")
        index = ids.index(item)
        target = index + delta
        if 0 <= target < len(ids):
            ids[index], ids[target] = ids[target], ids[index]
            self.queue.reorder(ids)
