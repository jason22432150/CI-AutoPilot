"""Multi-project local desktop UI."""
import queue
from contextlib import ExitStack
import sys
import sqlite3
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
import webbrowser
from autopilot import GitHub, Gate, get_token, validate, parse_status, STOP, completed_key, retry_delay, normalize_repo, parse_workflow_ids, workflow_summary, branch_advice
from ledger import Ledger, STALE_RESPONSE
from native_host import canonical_url
from notifications import notify
from app_icon import tk_icon
from github_tls import bundled_context, tls_self_test
from version_info import read_build_info, build_label, check_update_candidate, SHA
from artifact_verify import can_verify, verify_artifact
from artifact_download import can_download, download_artifact, DownloadCancelled
from update_prepare import installed_app, prepare_update
from update_helper import prepare_helper, launch_helper, valid_commit
from tray_bridge import TrayBridge, supported as tray_supported
from mac_menu import MacMenuBridge
from agent_loop import State, validate_binding, loop
from agent_lock import agent_lock, lock_directory, AgentBusy
from desktop_lock import desktop_lock, DesktopBusy
from codex_adapter import run_turn, find_codex, probe_codex
from timing import response_action
from projects import FIELDS, load_projects, save_projects, new_project, binding_conflict, limits, monitor_options

CONFIG = Path.home() / ".ci-autopilot.json"
REMOTE_STATUS_INTERVAL = 1.0
REMOTE_STATUS_BUSY_LIMIT = 3

class ActionButton(ttk.Button):
    """Keep disabled state visible even on native themes ignoring color maps."""
    def __init__(self, parent, *, text, command, state="normal"):
        self.label = text
        super().__init__(parent, text=text, command=command, style="Action.TButton")
        self.set_enabled(state != "disabled")

    def set_enabled(self, enabled):
        self.configure(state="normal" if enabled else "disabled",
                       text=self.label if enabled else "⊘ " + self.label,
                       takefocus=1 if enabled else 0)

class ProjectPanel:
    def __init__(self, app, config):
        self.app = app
        self.id = config["id"]
        self.events = queue.Queue()
        self.last_log = None
        self.cancel = None
        self.generation = 0
        self.ready = False
        self.ready_key = None
        self.browser_handoff = False
        self.remote_status_pending = False
        self.response_applying = False
        self.remote_status_failures = 0
        self.remote_status_due = 0.0
        self.auto_opened_key = None
        self.auto_open = tk.BooleanVar(value=False)
        self.active = None
        self.discovery_id = 0
        self.discovering = False
        self.fields = {}
        self.entries = []
        self.workflow_names = {}
        self.workflow_names_repo = None
        self.workflow_label = tk.StringVar(value="尚未取得 Workflow 名稱")
        frame = self.frame = ttk.Frame(app.tabs, padding=12)
        frame.columnconfigure(1, weight=1)
        labels = [("repo", "GitHub 專案網址／名稱"), ("branch", "分支"),
                  ("ids", "Workflow ID（可按下方選擇）"), ("url", "ChatGPT 對話網址")]
        for row, (key, label) in enumerate(labels):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
            var = tk.StringVar(value=config[key])
            self.fields[key] = var
            if key == "ids":
                workflow_frame = ttk.Frame(frame)
                workflow_frame.grid(row=row, column=1, sticky="ew", pady=5)
                entry = ttk.Entry(workflow_frame, textvariable=var)
                entry.pack(fill="x")
                ttk.Label(workflow_frame, textvariable=self.workflow_label,
                          wraplength=530).pack(anchor="w")
            else:
                entry = ttk.Entry(frame, textvariable=var)
                entry.grid(row=row, column=1, sticky="ew", pady=5)
            self.entries.append(entry)
        for key in ("repo", "ids"):
            self.fields[key].trace_add("write", self.refresh_workflow_label)
        self.refresh_workflow_label()
        budget_frame = ttk.Frame(frame)
        budget_frame.grid(row=8, column=1, sticky="e", pady=8)
        for key, label in (("max_rounds", "續接上限"), ("max_failures", "連敗上限")):
            ttk.Label(budget_frame, text=label).pack(side="left", padx=4)
            var = tk.StringVar(value=config[key])
            self.fields[key] = var
            entry = ttk.Entry(budget_frame, textvariable=var, width=5)
            entry.pack(side="left")
            self.entries.append(entry)
        self.reset_button = ActionButton(budget_frame, text="重設計數", command=self.reset_budget)
        self.reset_button.pack(side="left", padx=4)
        options = ttk.Frame(frame)
        options.grid(row=10, column=0, columnspan=2, sticky="ew", pady=5)
        ttk.Label(options, text="輪詢間隔（秒）").pack(side="left")
        for key, width in (("poll_interval", 5), ("message", 35)):
            if key == "message":
                ttk.Label(options, text="續接文字").pack(side="left", padx=6)
            var = tk.StringVar(value=config[key])
            self.fields[key] = var
            entry = ttk.Entry(options, textvariable=var, width=width)
            entry.pack(side="left", padx=3, fill="x", expand=key == "message")
            self.entries.append(entry)
        for key in ("agent_session", "agent_workspace", "agent_write"):
            self.fields[key] = tk.StringVar(value=config[key])
        self.fields["notifications"] = tk.StringVar(value=config["notifications"])
        self.notice_check = ttk.Checkbutton(options, text="桌面通知",
                                            variable=self.fields["notifications"],
                                            onvalue="1", offvalue="0")
        self.notice_check.pack(side="left", padx=4)
        self.status = tk.StringVar(value="尚未開始監控")
        ttk.Label(frame, textvariable=self.status, wraplength=620).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=12)
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="w")
        self.start_button = ActionButton(buttons, text="開始監控", command=self.start)
        self.start_button.pack(side="left")
        self.discover_button = ActionButton(buttons, text="選擇分支與 CI", command=self.discover)
        self.discover_button.pack(side="left", padx=4)
        ttk.Button(buttons, text="停止", command=self.stop).pack(side="left", padx=8)
        self.next_button = ActionButton(buttons, text="複製繼續並開啟對話",
                                      command=self.continue_chat, state="disabled")
        self.next_button.pack(side="left")
        self.chrome_button = ActionButton(frame, text="交給 Chrome（一次性）",
            command=lambda: self.continue_chat(browser_handoff=True), state="disabled")
        browser_options = ttk.Frame(frame)
        browser_options.grid(row=13, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(browser_options, text="CI 就緒時自動開啟指定對話（僅本次工作階段）",
                        variable=self.auto_open).pack(side="left")
        if sys.platform == "darwin":
            self.chrome_button.grid(row=12, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Button(buttons, text="續接紀錄", command=self.show_history).pack(side="left", padx=4)
        ttk.Label(frame, text="AI 回覆結束後貼上最後一行狀態標記").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(16, 4))
        self.marker_text = tk.StringVar()
        self.marker = ttk.Entry(frame, textvariable=self.marker_text)
        self.marker.grid(row=7, column=0, columnspan=2, sticky="ew")
        self.marker_button = ActionButton(frame, text="確認 AI 狀態", command=self.apply_marker, state="disabled")
        self.marker_text.trace_add("write", self.sync_marker_button)
        self.marker_button.grid(row=8, column=0, sticky="w", pady=8)
        ttk.Button(browser_options, text="查看待處理回報",
                   command=self.show_pending_status).pack(side="left", padx=4)
        self.agent_button = ActionButton(frame, text="Codex Agent 設定／啟動", command=self.agent_dialog)
        self.agent_button.grid(row=11, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(frame, text="⊘ 表示目前不可操作").grid(row=11, column=1, sticky="e", pady=4)
        self.log = tk.Text(frame, height=5, state="disabled")
        self.log.grid(row=9, column=0, columnspan=2, sticky="nsew")
        frame.rowconfigure(9, weight=1)
        self.restore_hint(self.config())

    def agent_dialog(self):
        if self.active:
            return
        dialog = tk.Toplevel(self.frame)
        dialog.title("Codex Agent（獨立工作階段）")
        dialog.transient(self.app.root)
        dialog.grab_set()
        panel = ttk.Frame(dialog, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="不會接管 ChatGPT 網頁。使用已登入的本機 Codex CLI。").pack(anchor="w")
        variables = {key: tk.StringVar(value=self.fields[key].get())
                     for key in ("agent_session", "agent_workspace", "agent_write")}
        ttk.Label(panel, text="Codex Session UUID").pack(anchor="w", pady=(10, 0))
        ttk.Entry(panel, textvariable=variables["agent_session"], width=56).pack(fill="x")
        ttk.Label(panel, text="本機 Git Repository 根目錄").pack(anchor="w", pady=(10, 0))
        ttk.Entry(panel, textvariable=variables["agent_workspace"], width=56).pack(fill="x")
        def choose():
            path = filedialog.askdirectory(parent=dialog)
            if path:
                variables["agent_workspace"].set(path)
        ttk.Button(panel, text="選擇目錄", command=choose).pack(anchor="w")
        ttk.Checkbutton(panel, text="允許 Codex workspace-write（預設唯讀）",
                        variable=variables["agent_write"], onvalue="1", offvalue="0").pack(anchor="w", pady=8)
        ttk.Label(panel, text="使用專案的 CI、輪數、連敗、間隔及續接文字設定；Agent 輪數與連敗上限為 100。", wraplength=520).pack(anchor="w")
        def launch():
            for key, value in variables.items():
                self.fields[key].set(value.get().strip())
            if self.start_agent():
                dialog.destroy()
        ttk.Button(panel, text="確認並啟動 Agent", command=launch).pack(anchor="e", pady=8)

    def start_agent(self):
        if self.active:
            return False
        cfg = {**self.config(), "_mode": "agent"}
        try:
            cfg["repo"] = normalize_repo(cfg["repo"])
            ids = parse_workflow_ids(cfg["ids"])
            max_turns, max_failures = limits(cfg)
            interval, message = monitor_options(cfg)
            if max_turns > 100 or max_failures > 100:
                raise ValueError("Agent 輪數及連敗上限必須介於 1 至 100")
            if not cfg["agent_session"] or not cfg["agent_workspace"] or cfg["agent_write"] not in {"0", "1"}:
                raise ValueError("請填寫 Session UUID 及本機工作區")
            if binding_conflict([p.active for p in self.app.panels if p is not self and p.active], cfg):
                raise ValueError("Repository / Branch、Session 或工作區已在使用中")
            if not messagebox.askyesno("啟動 Codex Agent",
                    "將在指定 Session 自動執行多輪任務，可能消耗 AI 額度。"
                    "請確認本機 Codex 的權限、工具及工作區；確定啟動？"):
                return False
            self.app.save()
        except Exception as exc:
            messagebox.showerror("Agent 設定錯誤", str(exc))
            return False
        self.stop(record=False)
        self.active = cfg
        self.cancel = threading.Event()
        self.set_locked(True)
        self.status.set("Agent：驗證本機工作區與 GitHub 綁定…")
        self.app.refresh_tab(self)
        threading.Thread(target=self.agent_worker,
                         args=(self.generation, self.cancel, cfg, ids),
                         daemon=False).start()
        return True

    def agent_worker(self, generation, cancel, cfg, ids):
        status = "HUMAN_REQUIRED"
        stage = "本機 Git 工作區、分支與 origin"
        def report(value):
            self.events.put((generation, "poll", "Agent：" + value))
        try:
            workspace = validate_binding(cfg["repo"], cfg["branch"], ids,
                                         cfg["agent_workspace"], cfg["agent_session"])
            if cancel.is_set():
                return
            report("Git 工作區及 Repository 綁定已驗證")
            stage = "Codex CLI 安裝及版本"
            executable = find_codex()
            report("Codex CLI 版本：" + probe_codex(executable))
            if cancel.is_set():
                return
            stage = "GitHub 授權"
            github = GitHub(get_token())
            report("已取得 GitHub 授權資料；尚未驗證 API 權限")
            interval, message = monitor_options(cfg)
            max_turns, max_failures = limits(cfg)
            write = cfg["agent_write"] == "1"
            session = cfg["agent_session"]
            stage = "跨程序 Agent 鎖定"
            with agent_lock(lock_directory(self.app.agent_path), cfg["repo"], cfg["branch"], workspace, session):
                if cancel.is_set():
                    return
                stage = "Session 持久化綁定"
                state = State(self.app.agent_path, session,
                              dict(repo=cfg["repo"].lower(), branch=cfg["branch"], ids=sorted(ids),
                                   workspace=str(workspace), write=write, message=message))
                def agent():
                    validate_binding(cfg["repo"], cfg["branch"], ids, workspace, session)
                    report("執行 Codex 回合…")
                    result = run_turn(workspace, session, message, workspace_write=write,
                                      cancel=cancel, executable=executable)
                    if result.status == "HUMAN_REQUIRED":
                        report("Codex 需要確認；請在原 Session 檢查回覆、登入及權限")
                    return result
                stage = "CI 查詢或 Agent 控制器"
                report("等待指定 CI 或恢復 Session…")
                status = loop(state, lambda: github.snapshot(cfg["repo"], cfg["branch"]),
                              ids, agent, cancel, max_turns=max_turns, max_failures=max_failures,
                              interval=interval, report=report)
        except AgentBusy:
            report("其他 CI-AutoPilot 程序正在使用此 Repository/Branch、Session 或工作區，或無法取得鎖定")
        except Exception:
            report("檢查失敗：" + stage + "；請確認對應設定後再啟動")
        finally:
            self.events.put((generation, "agent_done", status))

    def show_history(self):
        cfg = self.active or self.config()
        try:
            ids = parse_workflow_ids(cfg["ids"])
            validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
            rows = self.app.ledger.history(cfg)
        except Exception as exc:
            messagebox.showerror("無法讀取紀錄", str(exc))
            return
        dialog = tk.Toplevel(self.frame)
        dialog.title("本機 CI 續接紀錄 — " + cfg["repo"])
        dialog.geometry("780x380")
        ttk.Label(dialog, text="最近 200 筆已領取事件（UTC），不代表 AI 已實際送出訊息。").pack(anchor="w", padx=8, pady=8)
        panel = ttk.Frame(dialog)
        panel.pack(fill="both", expand=True, padx=8, pady=8)
        view = ttk.Treeview(panel, columns=("time", "sha", "result"), show="headings")
        for key, label, width in (("time", "領取時間 UTC", 160), ("sha", "Commit", 100),
                                  ("result", "Run ID / Attempt / 結果", 450)):
            view.heading(key, text=label)
            view.column(key, width=width)
        scroll = ttk.Scrollbar(panel, orient="vertical", command=view.yview)
        view.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        view.pack(fill="both", expand=True)
        for index, (event, created) in enumerate(rows):
            sha, runs = event
            view.insert("", "end", text=str(index),
                                 values=(created, sha[:12], f"{len(runs)} 個 CI 執行"))
            # One row per run keeps matrix of results readable without truncation.
            for run_id, attempt, result in runs:
                view.insert("", "end", values=("", sha[:12], f"{run_id} / {attempt} / {result}"))
        if not rows:
            ttk.Label(dialog, text="目前沒有已領取的 CI 紀錄").pack(pady=8)

    def restore_hint(self, cfg):
        try:
            ids = parse_workflow_ids(cfg["ids"])
            validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
        except (ValueError, TypeError):
            return
        try:
            phase = self.app.ledger.load_checkpoint(cfg)
            hints = {
                "monitoring": "上次監控中斷；按開始監控重新查詢 CI",
                "ready": "上次 CI 已完成；按開始監控重新驗證",
                "verifying": "上次續接驗證中斷；按開始監控重新驗證",
                "awaiting_response": "上次已領取續接；請確認 ChatGPT 是否已送出及回覆，再輸入狀態標記",
                "paused": "上次任務暫停；請檢查後手動開始",
                "stopped": "上次已停止；不會自動恢復"
            }
            if phase in hints:
                self.status.set(hints[phase])
            if phase == "awaiting_response":
                pending, _ = self.app.ledger.peek_status(cfg)
                if pending:
                    self.status.set("上次有尚未套用的 Chrome 回報；請查看待處理回報並人工核對，不會自動恢復")
        except Exception:
            self.status.set("無法讀取上次任務狀態；請核對本機資料庫")

    def show_pending_status(self):
        """Inspect durable evidence; never dispatch or fill a marker implicitly."""
        if self.active and self.active.get("_mode") == "agent":
            return
        try:
            cfg = self.config()
            validate(cfg["repo"], cfg["branch"], parse_workflow_ids(cfg["ids"]), cfg["url"])
            pending, tag = self.app.ledger.peek_status(cfg, nonblocking=True)
            if pending:
                label = "[AUTO:" + tag + "]" if tag in {
                    "WAIT_CI", "CONTINUE", "COMPLETED", "HUMAN_REQUIRED",
                    "BLOCKED", "CONTEXT_LIMIT"} else "未知標記（應停止）"
                self.status.set("尚未套用的 Chrome 回報：" + label +
                                "；請核對原對話最新完整回覆後人工確認")
            else:
                self.status.set("沒有待處理的 Chrome 回報；不代表上一輪未送出")
        except Exception:
            self.status.set("無法讀取待處理回報；請核對本機資料庫，勿重複送出")

    def checkpoint(self, phase):
        if self.active:
            self.app.ledger.checkpoint(self.active, phase)

    def config(self):
        cfg = {"id": self.id, **{k: self.fields[k].get().strip() for k in FIELDS}}
        # Keep incomplete/invalid draft text editable and saveable.
        try:
            cfg["repo"] = normalize_repo(cfg["repo"])
        except ValueError:
            pass
        return cfg

    def set_locked(self, locked):
        for entry in self.entries:
            entry.configure(state="disabled" if locked else "normal")
        self.start_button.set_enabled(not locked)
        self.reset_button.set_enabled(not locked)
        self.notice_check.configure(state="disabled" if locked else "normal")
        self.agent_button.set_enabled(not locked)
        agent_active = bool(self.active and self.active.get("_mode") == "agent")
        self.marker.configure(state="disabled" if agent_active else "normal")
        self.sync_marker_button()
        self.discover_button.set_enabled(not locked and not self.discovering)

    def sync_marker_button(self, *_):
        agent_active = bool(self.active and self.active.get("_mode") == "agent")
        self.marker_button.set_enabled(not agent_active and not self.response_applying
                                       and bool(self.marker_text.get().strip()))

    def alert(self, title, body):
        cfg = self.active or self.config()
        if cfg.get("notifications") == "0":
            return
        self.app.root.bell()
        name = cfg.get("repo") or "CI-AutoPilot"
        # Never pass raw API errors, URLs or AI text to OS notifications.
        threading.Thread(target=notify, args=(title, f"{name}：{body}"),
                         daemon=True).start()

    def refresh_workflow_label(self, *_):
        try:
            repo = normalize_repo(self.fields["repo"].get()).casefold()
            ids = parse_workflow_ids(self.fields["ids"].get())
        except ValueError:
            self.workflow_label.set("尚未選擇有效 Workflow")
            return
        names = self.workflow_names if self.workflow_names_repo == repo else {}
        self.workflow_label.set("、".join(names.get(i, f"ID {i}（名稱待查詢）") for i in sorted(ids)))

    def remember_workflow_names(self, repo, items):
        repo = normalize_repo(repo).casefold()
        if repo != self.workflow_names_repo:
            self.workflow_names = {}
            self.workflow_names_repo = repo
        self.workflow_names.update({i: name for i, name in items.items()
                                    if isinstance(name, str) and name.strip()})
        self.refresh_workflow_label()

    def discover(self):
        if self.active or self.discovering:
            return
        try:
            repo = normalize_repo(self.config()["repo"])
        except ValueError as exc:
            messagebox.showerror("GitHub 專案設定", str(exc))
            return
        self.fields["repo"].set(repo)
        self.app.refresh_tab(self)
        self.discovery_id += 1
        request_id = self.discovery_id
        self.discovering = True
        self.discover_button.set_enabled(False)
        self.status.set("查詢分支及 Workflow…")
        def worker():
            try:
                github = GitHub(get_token())
                branches, workflows = github.discover(repo)
                try:
                    recent = github.recent_workflow_branches(repo)
                except Exception:
                    recent = None
                self.events.put((request_id, "discovered", (repo, (branches, workflows, recent), None)))
            except Exception as exc:
                self.events.put((request_id, "discovered", (repo, None, str(exc))))
        threading.Thread(target=worker, daemon=True).start()

    def show_discovery(self, repo, data, error):
        if self.active or self.config()["repo"] != repo:
            return
        if error:
            self.status.set("查詢失敗：" + error)
            return
        branches, workflows, recent = data
        self.remember_workflow_names(repo, {w["id"]: w["name"] for w in workflows})
        self.status.set("請選擇分支及要等待的 Workflow")
        dialog = tk.Toplevel(self.frame)
        dialog.title("選擇 GitHub Actions")
        dialog.transient(self.app.root)
        dialog.grab_set()
        dialog.geometry("740x460")
        panel = ttk.Frame(dialog, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="分支").pack(anchor="w")
        branch = tk.StringVar(value=self.fields["branch"].get())
        if branch.get() not in branches and branches:
            branch.set(branches[0])
        ttk.Combobox(panel, textvariable=branch, values=branches, state="readonly").pack(fill="x")
        ttk.Label(panel, text="選取每次必須完成的 Workflow（可複選）").pack(anchor="w", pady=8)
        box = tk.Listbox(panel, selectmode="multiple", exportselection=False)
        box.pack(fill="both", expand=True)
        try:
            selected = parse_workflow_ids(self.fields["ids"].get())
        except ValueError:
            selected = frozenset()
        for i, item in enumerate(workflows):
            seen = (recent or {}).get(item["id"], [])
            hint = "最近分支：" + "、".join(seen[:2]) if seen else "最近分支：未知"
            box.insert("end", f"{item['name']} ({item['id']}) — {hint}")
            if item["id"] in selected:
                box.selection_set(i)
        advice = tk.StringVar()
        ttk.Label(panel, textvariable=advice, wraplength=680).pack(anchor="w", pady=6)
        def refresh_advice(*_):
            ids = {workflows[i]["id"] for i in box.curselection()}
            advice.set(branch_advice(branch.get(), ids, recent))
            apply_button.set_enabled(bool(ids) and branch.get() in branches)
        def apply():
            ids = [str(workflows[i]["id"]) for i in box.curselection()]
            if not ids or branch.get() not in branches:
                messagebox.showerror("未選取", "至少選取一個 Workflow 及有效分支", parent=dialog)
                return
            self.fields["branch"].set(branch.get())
            self.fields["ids"].set(",".join(ids))
            self.status.set("已套用分支與 Workflow；" + branch_advice(branch.get(), {int(i) for i in ids}, recent))
            dialog.destroy()
        apply_button = ActionButton(panel, text="套用", command=apply, state="disabled")
        apply_button.pack(anchor="e", pady=8)
        branch.trace_add("write", refresh_advice)
        box.bind("<<ListboxSelect>>", refresh_advice)
        refresh_advice()

    def reset_budget(self):
        if self.active:
            return
        cfg = self.config()
        try:
            ids = parse_workflow_ids(cfg["ids"])
            validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
            limits(cfg)
            if not messagebox.askyesno("重設計數", "重設此綁定的續接及連敗計數？已處理的 CI 仍不會重複領取。"):
                return
            self.app.ledger.reset_budget(cfg)
            self.status.set("已重設計數；歷史 CI 收據保留")
        except Exception as exc:
            messagebox.showerror("重設失敗", str(exc))

    def start(self, confirmed_response=False, expected_turn=None, *, require_turn=False):
        # Response outcome: True=committed, False=definitively stale,
        # None=cancelled or failed/uncertain; retain input in the latter case.
        if self.active and self.active.get("_mode") == "agent":
            return
        cfg = self.config()
        try:
            cfg["repo"] = normalize_repo(cfg["repo"])
            ids = parse_workflow_ids(cfg["ids"])
            validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
            if binding_conflict(
                [p.active for p in self.app.panels if p is not self and p.active], cfg
            ):
                raise ValueError("其他執行中的專案已使用相同 Repository/Branch 或對話")
            limits(cfg)
            monitor_options(cfg)
            phase = self.app.ledger.load_checkpoint(cfg)
            if confirmed_response and phase != "awaiting_response":
                self.status.set("沒有等待確認的 AI 回覆；未套用 WAIT_CI")
                return False
            if confirmed_response:
                pending, current_turn = self.app.ledger.response_turn(cfg)
                if not pending or (require_turn and current_turn != expected_turn):
                    if require_turn:
                        self.stop(record=False, preserve_response=True)
                    self.status.set(STALE_RESPONSE + "；未套用 WAIT_CI")
                    return False
                expected_turn = current_turn
            if not confirmed_response and phase == "awaiting_response":
                self.status.set("尚未確認上次 AI 回覆；請先輸入狀態標記，或明確停止任務")
                return
            rounds, failures, reason = self.app.ledger.budget(cfg)
            if reason:
                self.stop(phase="paused")
                self.status.set(reason + "；請檢查任務後重設計數或調整上限")
                return
            self.app.save()
            if confirmed_response and not self.app.ledger.resume_wait_ci(cfg, expected_turn=expected_turn):
                if require_turn:
                    self.stop(record=False, preserve_response=True)
                self.status.set(STALE_RESPONSE + "；未套用 WAIT_CI")
                return
        except Exception as exc:
            messagebox.showerror("設定錯誤", str(exc))
            return
        self.stop(record=False)
        self.active = cfg
        try:
            if not confirmed_response:
                self.checkpoint("monitoring")
        except Exception as exc:
            self.stop(record=False)
            self.status.set("任務狀態保存失敗：" + str(exc))
            return
        self.set_locked(True)
        self.cancel = threading.Event()
        self.status.set("查詢 GitHub Actions…")
        self.app.refresh_tab(self)
        threading.Thread(target=self.worker,
                         args=(self.generation, self.cancel, cfg, ids), daemon=True).start()
        return True

    def worker(self, generation, cancel, cfg, ids):
        if cancel.is_set():
            return
        self.events.put((generation, "poll", "查詢 GitHub Actions…"))
        try:
            github = GitHub(get_token())
        except Exception as exc:
            self.events.put((generation, "error", str(exc)))
            return
        interval, _ = monitor_options(cfg)
        gate = Gate(ids)
        failures = 0
        consumed = None
        last_names = {}
        while not cancel.is_set():
            try:
                sha, runs = github.snapshot(cfg["repo"], cfg["branch"])
                failures = 0
                names = {run["workflow_id"]: run["name"] for run in runs
                         if run.get("head_sha") == sha and run.get("workflow_id") in ids
                         and isinstance(run.get("name"), str) and run["name"].strip()}
                if names and names != last_names:
                    self.events.put((generation, "workflow_names", (cfg["repo"], names)))
                    last_names = names
                summary = workflow_summary(ids, sha, runs)
                ready = gate.observe(sha, runs)
                key = gate.announced if ready else None
                if ready and self.app.ledger.consumed(cfg, key):
                    ready = False
                    consumed = key
                current = completed_key(ids, sha, runs)
                if current is not None and current == consumed:
                    summary += "；無新增 CI 執行／重跑，等待新事件"
                elif current is not None and not ready:
                    summary += "；等待再次確認"
                if ready:
                    rounds, failures, reason = self.app.ledger.budget(cfg)
                    if reason:
                        self.events.put((generation, "error", reason))
                        return
                    self.events.put((generation, "ready", (summary + f"；所有指定 CI 完成；已續接 {rounds} 輪，連續非成功 {failures} 輪", key)))
                    return
                self.events.put((generation, "poll", summary))
            except Exception as exc:
                gate.candidate = None
                failures += 1
                delay = retry_delay(exc, failures)
                if delay is None:
                    self.events.put((generation, "error", str(exc)))
                    return
                self.events.put((generation, "poll", f"暫時性錯誤：{exc}；{delay:.0f} 秒後重試 ({failures}/5)"))
                cancel.wait(delay)
                continue
            cancel.wait(interval)

    def drain(self):
        self.poll_remote_status()
        while True:
            try:
                generation, kind, text = self.events.get_nowait()
            except queue.Empty:
                return
            if kind == "discovered":
                if generation == self.discovery_id:
                    self.discovering = False
                    self.discover_button.set_enabled(not self.active)
                    self.show_discovery(*text)
                continue
            if generation != self.generation:
                continue
            if kind == "workflow_names":
                self.remember_workflow_names(*text)
                continue
            if kind == "agent_done":
                cancelled = self.cancel is not None and self.cancel.is_set()
                self.stop(record=False, agent_finished=True)
                self.status.set("Agent 已停止：" + ("使用者取消" if cancelled else text))
                self.alert("Agent 已停止", "請返回程式確認任務狀態")
                continue
            if kind == "ready":
                text, self.ready_key = text
            if kind == "verified":
                self.finish_continue(text)
                continue
            self.status.set(text)
            if text != self.last_log:
                self.log.configure(state="normal")
                self.log.insert("end", text + "\n")
                if int(self.log.index("end-1c").split(".")[0]) > 200:
                    self.log.delete("1.0", "51.0")
                self.log.see("end")
                self.log.configure(state="disabled")
                self.last_log = text
            if kind == "ready":
                try:
                    self.checkpoint("ready")
                except Exception as exc:
                    self.stop(record=False)
                    self.status.set("任務狀態保存失敗：" + str(exc))
                    continue
                self.ready = True
                self.next_button.set_enabled(True)
                self.chrome_button.set_enabled(sys.platform == "darwin")
                self.open_ready_dialog()
                self.alert("CI 已全部完成", "請返回程式確認續接")
            elif kind == "error":
                self.stop(phase="paused")
                self.status.set("已暫停：" + text)
                self.alert("監控已暫停", "請返回程式查看詳細原因")
            self.app.refresh_tab(self)

    def open_ready_dialog(self):
        """Opt-in navigation only; no receipt, clipboard, or message submission."""
        if (not self.auto_open.get() or not self.ready or not self.active
                or self.active.get("_mode") == "agent" or self.ready_key is None
                or self.auto_opened_key == self.ready_key):
            return
        self.auto_opened_key = self.ready_key
        try:
            url = canonical_url(self.active["url"])
            if webbrowser.open(url):
                self.status.set("CI 已就緒；已要求開啟指定對話，仍需確認續接")
            else:
                self.status.set("CI 已就緒；未能開啟瀏覽器，請手動確認續接")
        except Exception:
            self.status.set("CI 已就緒；瀏覽器開啟失敗，請手動確認續接")

    def stop(self, record=True, phase="stopped", agent_finished=False, *, preserve_response=False):
        if self.active and self.active.get("_mode") == "agent" and not agent_finished:
            if self.cancel:
                self.cancel.set()
            self.status.set("Agent 停止中；等待背景程序清理…")
            return
        if self.active and self.active.get("_mode") == "agent":
            record = False
        error = None
        if preserve_response:
            # Local fail-closed stop after a ledger read failure. Do not write
            # or revoke anything in a possibly unavailable database.
            record = False
        if record:
            try:
                if self.active:
                    self.checkpoint(phase)
                else:
                    cfg = self.config()
                    ids = parse_workflow_ids(cfg["ids"])
                    validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
                    self.app.ledger.checkpoint(cfg, phase)
            except (ValueError, TypeError):
                pass
            except Exception as exc:
                error = str(exc)
        if self.browser_handoff and self.active and not preserve_response:
            try:
                self.app.ledger.revoke_browser(self.active)
            except Exception:
                error = "Chrome 交接撤銷失敗；請勿領取，交接將逾時"
        if self.cancel:
            self.cancel.set()
        self.discovery_id += 1
        self.discovering = False
        self.generation += 1
        self.ready = False
        self.ready_key = None
        self.browser_handoff = False
        self.remote_status_pending = False
        self.remote_status_failures = 0
        self.remote_status_due = 0.0
        self.auto_opened_key = None
        if record or preserve_response:
            self.auto_open.set(False)
        self.active = None
        self.last_log = None
        self.set_locked(False)
        self.next_button.set_enabled(False)
        self.chrome_button.set_enabled(False)
        self.status.set("已停止" if not error else "已停止；狀態保存失敗：" + error)
        self.app.refresh_tab(self)
        return error is None

    def continue_chat(self, browser_handoff=False):
        if not self.ready or not self.active:
            return
        try:
            self.checkpoint("verifying")
        except Exception as exc:
            self.stop(record=False)
            self.status.set("任務狀態保存失敗：" + str(exc))
            return
        self.ready = False
        self.browser_handoff = browser_handoff
        self.next_button.set_enabled(False)
        self.chrome_button.set_enabled(False)
        self.status.set("重新確認目前 CI 狀態…")
        threading.Thread(target=self.verify, args=(self.generation, dict(self.active),
                         self.ready_key), daemon=True).start()

    def verify(self, generation, cfg, key):
        try:
            ids = parse_workflow_ids(cfg["ids"])
            sha, runs = GitHub(get_token()).snapshot(cfg["repo"], cfg["branch"])
            if completed_key(ids, sha, runs) != key:
                raise RuntimeError("CI 狀態已變更，請重新啟動監控")
            self.events.put((generation, "verified", key))
        except Exception as exc:
            self.events.put((generation, "error", str(exc)))

    def finish_continue(self, key):
        if not self.active or key != self.ready_key:
            return
        try:
            claimed, info = self.app.ledger.claim_guarded(self.active, key, browser_handoff=self.browser_handoff)
            if not claimed:
                self.stop()
                self.status.set("已暫停：" + info)
                return
        except Exception as exc:
            self.stop()
            self.status.set("保存續接紀錄失敗：" + str(exc))
            return
        self.ready_key = None
        if self.browser_handoff:
            self.remote_status_pending = True
            self.remote_status_failures = 0
            self.remote_status_due = 0.0
            self.status.set(info + "；Chrome 交接已核准，請在擴充功能領取（3 分鐘內）")
            self.app.refresh_tab(self)
        else:
            self.open_manual_handoff(info)

    def open_manual_handoff(self, info):
        url = self.active["url"]
        _, message = monitor_options(self.active)
        try:
            self.app.root.clipboard_clear()
            self.app.root.clipboard_append(message)
            if webbrowser.open(url):
                self.status.set(info + "；已複製訊息，請確認並送出")
            else:
                self.status.set(info + "；已複製訊息，請自行開啟指定對話")
        except Exception as exc:
            self.stop(record=False)
            self.status.set("已記錄續接，但剪貼簿或瀏覽器操作失敗；請手動確認，不要重複領取")
        self.app.refresh_tab(self)

    def direct_continue(self, expected_turn=None, *, require_turn=False):
        """User-confirmed continuation of the same Web conversation, without CI."""
        if self.discovering or self.app.update_pending:
            self.status.set("正在查詢或準備更新；請稍後確認 AI 狀態")
            return
        cfg = self.config()
        generation = self.generation
        try:
            ids = parse_workflow_ids(cfg["ids"])
            validate(cfg["repo"], cfg["branch"], ids, cfg["url"])
            monitor_options(cfg)
            limits(cfg)
            if self.app.ledger.load_checkpoint(cfg) != "awaiting_response":
                self.status.set("沒有等待確認的 AI 回覆；不會直接續接")
                return False
            pending, current_turn = self.app.ledger.response_turn(cfg)
            if not pending or (require_turn and current_turn != expected_turn):
                if require_turn:
                    self.stop(record=False, preserve_response=True)
                self.status.set(STALE_RESPONSE)
                return False
            expected_turn = current_turn
            if binding_conflict([p.active for p in self.app.panels if p is not self and p.active], cfg):
                raise ValueError("其他執行中的專案已使用相同 Repository/Branch 或對話")
            if not messagebox.askyesno("確認直接續接",
                    "請確認這是指定對話最新且已完整結束的 AI 回覆。"
                    "確認後會領取一輪、複製續接文字並開啟原對話；仍須自行送出。"
                    "不要重複使用上一輪的狀態標記。", parent=self.app.root):
                self.status.set("已取消直接續接；仍等待 AI 回覆確認")
                return
            if (generation != self.generation or cfg != self.config()
                    or self.discovering or self.app.update_pending
                    or binding_conflict([p.active for p in self.app.panels if p is not self and p.active], cfg)):
                return
            self.app.save()
            claimed, info = self.app.ledger.claim_direct(cfg, expected_turn=expected_turn)
            if not claimed:
                if require_turn and info == STALE_RESPONSE:
                    self.stop(record=False, preserve_response=True)
                    self.status.set(STALE_RESPONSE)
                    return False
                self.status.set("未續接：" + info)
                return None
        except Exception:
            self.status.set("直接續接檢查或紀錄失敗；請先確認任務狀態")
            return
        self.stop(record=False)
        self.active = cfg
        self.set_locked(True)
        self.open_manual_handoff(info)
        # The direct-turn reservation committed, even if the clipboard/open
        # side effect was uncertain. Never replay the previous marker.
        return True

    def poll_remote_status(self):
        """Poll only an explicitly claimed Chrome handoff, with bounded lock retries."""
        if (not self.active or self.active.get("_mode") == "agent"
                or not self.remote_status_pending or self.response_applying):
            return
        now = time.monotonic()
        if now < self.remote_status_due:
            return
        self.remote_status_due = now + REMOTE_STATUS_INTERVAL
        try:
            accepted, tag, turn_id = self.app.ledger.peek_status_record(self.active, nonblocking=True)
        except Exception as exc:
            self.remote_status_failures += 1
            code = getattr(exc, "sqlite_errorcode", None)
            busy = (isinstance(exc, sqlite3.Error) and isinstance(code, int)
                    and (code & 0xff) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))
            if busy and self.remote_status_failures < REMOTE_STATUS_BUSY_LIMIT:
                self.status.set(f"Chrome 狀態資料庫暫時鎖定；重試 "
                                f"{self.remote_status_failures}/{REMOTE_STATUS_BUSY_LIMIT}")
                return
            # Invalidate queued worker events and stop local dispatch without
            # pretending a failed database write revoked the remote channel.
            self.stop(record=False, preserve_response=True)
            reason = "資料庫持續鎖定" if busy else "資料庫讀取或交易失敗"
            message = ("已安全暫停本機調度：" + reason +
                       "；原輪次及回報狀態未確認，請回原對話與桌面核對；勿重複領取或送出")
            self.status.set(message)
            self.log.configure(state="normal")
            self.log.insert("end", message + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")
            self.alert("Chrome 狀態回報暫停", "請人工核對原輪次及本機資料庫")
            return
        if self.remote_status_failures:
            self.remote_status_failures = 0
            self.status.set("Chrome 狀態資料庫已恢復；等待原輪次回報")
        if accepted:
            # Disable polling before a modal dialog or transition. Failed or
            # cancelled transitions leave the report for explicit recovery.
            self.remote_status_pending = False
            self.status.set("已收到 Chrome 回報的 AI 狀態")
            raw = self.marker_text.get()
            self.response_applying = True
            self.sync_marker_button()
            try:
                outcome = self.apply_status_tag(tag, source="chrome", expected_turn=turn_id, require_turn=True)
                # An existing manual draft belongs to the preceding turn.
                # Never carry it forward after a successful remote transition.
                if outcome is True and self.marker_text.get() == raw:
                    self.marker.delete(0, "end")
            finally:
                self.response_applying = False
                self.sync_marker_button()

    def apply_marker(self):
        if self.response_applying or (self.active and self.active.get("_mode") == "agent"):
            return
        if not self.marker_text.get().strip():
            return
        raw = self.marker_text.get()
        tag = parse_status(raw)
        # Do not remove the inbox before a durable transition. The GUI thread
        # serializes manual/remote actions; turn/checkpoint transactions revoke
        # the competing response channel on successful transition.
        self.remote_status_pending = False
        self.response_applying = True
        self.sync_marker_button()
        try:
            outcome = self.apply_status_tag(tag, source="desktop")
            if self.marker_text.get() == raw:
                # A definitively rejected stale marker must not remain available
                # for a future turn. An uncertain transition keeps the input.
                if outcome is True or outcome is False:
                    self.marker.delete(0, "end")
                else:
                    self.marker.selection_range(0, "end")
        finally:
            self.response_applying = False
            self.sync_marker_button()

    def apply_status_tag(self, tag, source="desktop", expected_turn=None, *, require_turn=False):
        action = response_action(tag)
        prefix = "Chrome 回報：" if source == "chrome" else ""
        if action == "stop":
            if require_turn:
                try:
                    committed = self.app.ledger.stop_response(
                        self.active, "stopped", expected_turn=expected_turn)
                except Exception:
                    self.stop(record=False, preserve_response=True)
                    self.status.set("已安全停止本機調度，但停止狀態保存失敗；原輪次未確認，請核對待處理回報")
                    return None
                if not committed:
                    self.stop(record=False, preserve_response=True)
                    self.status.set(STALE_RESPONSE + "；未停止目前任務")
                    return False
                self.stop(record=False)
            elif not self.stop():
                self.status.set("已停止本機調度，但狀態保存或撤銷失敗；請核對待處理回報，勿重複送出")
                return None
            self.status.set("已停止：" + prefix + (tag or "無法辨識 AI 狀態"))
            if tag != "COMPLETED":
                self.alert("任務需要確認", "AI 已要求停止或狀態無法辨識")
            else:
                self.alert("任務已完成", "已停止監控")
            return True
        elif action == "monitor":
            return self.start(confirmed_response=True, expected_turn=expected_turn, require_turn=require_turn)
        else:
            return self.direct_continue(expected_turn=expected_turn, require_turn=require_turn)

class App:
    def __init__(self, root, config_path=None, ledger_path=None, agent_path=None):
        self.root = root
        self.config_path = Path(config_path) if config_path is not None else CONFIG
        self.agent_path = Path(agent_path) if agent_path is not None else Path.home() / ".ci-autopilot-agent.sqlite3"
        self.build_info = read_build_info()
        self.update_events = queue.Queue()
        self.update_pending = False
        self.update_url = None
        self.update_candidate = None
        self.download_cancel = None
        self.download_progress = queue.Queue()
        self.preparing = False
        self.handoff_events = queue.Queue()
        self.handoff_pending = False
        self.install_path = installed_app()
        root.title("CI-AutoPilot · " + build_label(self.build_info))
        # Some native themes (notably Aqua) do not honor custom colors.
        # The explicit disabled label remains visible in those themes.
        ttk.Style(root).map("Action.TButton", foreground=[("disabled", "#858585")])
        if sys.platform != "darwin":
            self.icon = tk.PhotoImage(master=root, data=tk_icon())
            root.iconphoto(True, self.icon)
        root.geometry("840x620")
        self.panels = []
        self.native_menu = sys.platform == "darwin"
        self.tray_name = "選單列" if self.native_menu else "系統匣"
        self.tray = MacMenuBridge() if self.native_menu else TrayBridge()
        self.tray_status = tk.StringVar(value="未啟用" + self.tray_name)
        self.ledger = Ledger(ledger_path if ledger_path is not None else
                             Path.home() / ".ci-autopilot-receipts.sqlite3")
        toolbar = ttk.Frame(root, padding=8)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="新增專案", command=self.add).pack(side="left")
        ttk.Button(toolbar, text="移除專案", command=self.remove).pack(side="left", padx=5)
        ttk.Button(toolbar, text="儲存設定", command=self.save_ui).pack(side="left")
        ttk.Button(toolbar, text="全部停止", command=self.stop_all).pack(side="right")
        ttk.Button(toolbar, text="最小化", command=root.iconify).pack(side="right", padx=5)
        if self.native_menu or tray_supported():
            ttk.Button(toolbar, text="啟用" + self.tray_name, command=self.enable_tray).pack(side="right")
        self.overview = tk.StringVar(value="")
        summary_bar = ttk.Frame(root, padding=(8, 0))
        summary_bar.pack(fill="x")
        ttk.Label(summary_bar, textvariable=self.overview).pack(side="left")
        ttk.Label(summary_bar, textvariable=self.tray_status).pack(side="left", padx=8)
        ttk.Button(summary_bar, text="專案總覽", command=self.show_overview).pack(side="right")
        version_bar = ttk.Frame(root, padding=(8, 3))
        version_bar.pack(fill="x")
        self.update_status = tk.StringVar(value=build_label(self.build_info))
        ttk.Label(version_bar, textvariable=self.update_status, wraplength=490).pack(side="left", fill="x", expand=True)
        self.update_button = ActionButton(version_bar, text="檢查更新", command=self.start_update_check)
        self.update_button.pack(side="right", padx=4)
        self.download_button = ActionButton(version_bar, text="開啟下載頁", command=self.open_update, state="disabled")
        self.download_button.pack(side="right")
        self.verify_button = ActionButton(version_bar, text="驗證下載檔", command=self.start_verify_download, state="disabled")
        self.verify_button.pack(side="right", padx=4)
        download_bar = ttk.Frame(root, padding=(8, 0))
        download_bar.pack(fill="x")
        self.transfer_status = tk.StringVar(value="")
        ttk.Label(download_bar, textvariable=self.transfer_status, wraplength=500).pack(side="left", fill="x", expand=True)
        self.transfer_button = ActionButton(download_bar, text="下載並驗證", command=self.start_download, state="disabled")
        self.transfer_button.pack(side="right", padx=4)
        self.cancel_download_button = ActionButton(download_bar, text="取消下載", command=self.cancel_download, state="disabled")
        self.cancel_download_button.pack(side="right")
        self.prepare_button = ActionButton(download_bar, text="備份並準備安裝", command=self.start_prepare, state="disabled")
        self.prepare_button.pack(side="right", padx=4)
        install_bar = ttk.Frame(root, padding=(8, 0))
        install_bar.pack(fill="x")
        self.install_button = ActionButton(install_bar, text="退出並安裝更新（實驗）",
                                           command=self.start_install, state="disabled")
        self.install_button.pack(side="right")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=8)
        try:
            configs = load_projects(self.config_path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("設定讀取失敗", f"{exc}\n原設定檔未修改；請修正後重新開啟。")
            root.destroy()
            return
        for config in configs:
            self.add(config)
        root.after(200, self.drain)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def start_update_check(self):
        if self.update_pending:
            return
        self.update_pending = True
        self.update_url = None
        self.update_candidate = None
        self.verify_button.set_enabled(False)
        self.download_button.set_enabled(False)
        self.transfer_button.set_enabled(False)
        self.prepare_button.set_enabled(False)
        self.update_button.set_enabled(False)
        self.transfer_status.set("")
        self.update_status.set("檢查 Alpha 建置及 CI…")
        info = dict(self.build_info)
        def worker():
            try:
                result = check_update_candidate(GitHub(get_token()), info)
            except Exception:
                result = ("更新查詢失敗；請確認 GitHub 授權、網路及 API 限額", None)
            self.update_events.put(result)
        threading.Thread(target=worker, daemon=True).start()

    def drain_update(self):
        while True:
            try:
                received, total = self.download_progress.get_nowait()
            except queue.Empty:
                break
            if self.download_cancel is not None and not self.download_cancel.is_set():
                self.transfer_status.set(f"下載 {received * 100 // total}%（{received}/{total} bytes）"
                                         if received < total else "下載完成；正在驗證…")
        try:
            message, candidate = self.update_events.get_nowait()
        except queue.Empty:
            return
        if self.download_cancel is not None:
            self.download_cancel = None
            self.cancel_download_button.set_enabled(False)
            self.transfer_status.set("")
        self.preparing = False
        self.update_pending = False
        self.update_candidate = candidate
        self.update_url = candidate["url"] if candidate else None
        self.update_status.set(message)
        self.update_button.set_enabled(True)
        self.download_button.set_enabled(candidate is not None)
        self.verify_button.set_enabled(can_verify(candidate))
        self.transfer_button.set_enabled(can_download(candidate))
        self.sync_prepare_button()

    def sync_prepare_button(self):
        idle = not any(p.active or p.discovering for p in self.panels)
        self.prepare_button.set_enabled(bool(self.install_path and not self.update_pending
                                             and can_download(self.update_candidate) and idle))
        self.install_button.set_enabled(self.can_install())

    def can_install(self):
        candidate = self.update_candidate
        return bool(self.install_path and not self.update_pending and not self.handoff_pending
                    and can_download(candidate) and valid_commit(self.build_info.get("commit"))
                    and self.build_info["commit"] != candidate["commit"]
                    and self.build_info["target"] == candidate["target"]
                    and not any(p.active or p.discovering for p in self.panels))

    def start_install(self):
        if not self.can_install():
            return
        artifact = filedialog.askopenfilename(parent=self.root, title="選擇原始 GitHub Artifact ZIP",
                                               filetypes=[("ZIP", "*.zip")])
        if not artifact or not self.can_install():
            return
        parent = filedialog.askdirectory(parent=self.root, title="選擇獨立更新器存放目錄")
        if not parent or not self.can_install():
            return
        candidate = dict(self.update_candidate)
        if not messagebox.askyesno("準備實驗性更新",
                "先停止所有專案及其他 CI-AutoPilot（含舊版）。將複製目前 App，重新驗證封裝。"
                "更新會替換目前 App 並保留舊版；尚未完成實機驗收。確定準備？", parent=self.root):
            return
        if not self.can_install():
            return
        info, source = dict(self.build_info), self.install_path
        self.handoff_pending = self.update_pending = True
        for button in (self.update_button, self.download_button, self.verify_button,
                       self.transfer_button, self.prepare_button, self.install_button):
            button.set_enabled(False)
        self.update_status.set("驗證封裝並準備獨立更新器…")
        def worker():
            try:
                verify_artifact(artifact, candidate)
                pair = prepare_helper(source, artifact, parent, info, candidate["commit"])
                self.handoff_events.put((pair, candidate))
            except Exception:
                self.handoff_events.put((None, candidate))
        threading.Thread(target=worker, daemon=False).start()

    def finish_install(self):
        try:
            pair, candidate = self.handoff_events.get_nowait()
        except queue.Empty:
            return True
        self.handoff_pending = self.update_pending = False
        self.update_events.put(("獨立更新器已準備；尚未安裝" if pair else "準備更新器失敗", candidate))
        self.drain_update()
        if not pair:
            return True
        exe, plan = pair
        if not self.can_install() or self.update_candidate != candidate:
            self.update_status.set("專案或更新狀態已變更，未執行安裝；更新器目錄：" + str(plan.parent))
            return True
        if not messagebox.askyesno("確認退出並安裝",
                "將儲存設定並關閉主程式，由獨立程序執行更新。"
                "完成後可選擇立即開啟新版或稍後手動開啟。"
                "\n更新器目錄：" + str(plan.parent), parent=self.root):
            self.update_status.set("已取消安裝；更新器目錄：" + str(plan.parent))
            return True
        if not self.can_install() or self.update_candidate != candidate:
            return True
        try:
            self.save()
            launch_helper(exe, plan)
        except Exception:
            self.update_status.set("更新器啟動失敗；目前 App 未退出。更新器目錄：" + str(plan.parent))
            return True
        for panel in self.panels:
            panel.stop(record=False)
        self.tray.close()
        self.root.destroy()
        return False

    def open_update(self):
        if self.update_url:
            webbrowser.open(self.update_url)

    def start_verify_download(self):
        if self.update_pending or not can_verify(self.update_candidate):
            return
        path = filedialog.askopenfilename(parent=self.root, title="選擇原始 GitHub Artifact ZIP",
                                          filetypes=[("ZIP", "*.zip")])
        if not path:
            return
        candidate = dict(self.update_candidate)
        self.update_pending = True
        self.update_button.set_enabled(False)
        self.download_button.set_enabled(False)
        self.verify_button.set_enabled(False)
        self.transfer_button.set_enabled(False)
        self.prepare_button.set_enabled(False)
        self.update_status.set("正在驗證外層 Artifact 與內層封裝…")
        def worker():
            try:
                verify_artifact(path, candidate)
                message = "SHA-256 雙層驗證通過：" + candidate["commit"][:8] + "；請自行解壓、停止監控後安裝"
            except ValueError as exc:
                message = "驗證失敗：" + str(exc)
            except Exception:
                message = "無法驗證 ZIP；請重新下載原始 Artifact"
            self.update_events.put((message, candidate))
        threading.Thread(target=worker, daemon=True).start()

    def start_download(self):
        if self.update_pending or not can_download(self.update_candidate):
            return
        parent = filedialog.askdirectory(parent=self.root, title="選擇新版下載目錄")
        if not parent:
            return
        candidate = dict(self.update_candidate)
        cancel = self.download_cancel = threading.Event()
        self.update_pending = True
        for button in (self.update_button, self.download_button, self.verify_button, self.transfer_button, self.prepare_button):
            button.set_enabled(False)
        self.cancel_download_button.set_enabled(True)
        self.update_status.set("下載 Alpha 建置；不會安裝或停止監控")
        self.transfer_status.set("準備下載…")
        def worker():
            try:
                path = download_artifact(parent, candidate, get_token(), cancel,
                                         lambda received, total: self.download_progress.put((received, total)))
                message = "下載與雙層 SHA-256 驗證通過；檔案：" + str(path)
            except DownloadCancelled:
                message = "已取消下載；未安裝更新"
            except ValueError as exc:
                message = "下載失敗：" + str(exc) if not cancel.is_set() else "已取消下載"
            except Exception:
                message = "下載或驗證失敗；請重新檢查更新，或使用瀏覽器下載"
            self.update_events.put((message, candidate))
        threading.Thread(target=worker, daemon=False).start()

    def cancel_download(self):
        if self.download_cancel is not None:
            self.download_cancel.set()
            self.cancel_download_button.set_enabled(False)
            self.transfer_status.set("取消中；等待下載清理…")

    def start_prepare(self):
        if (self.update_pending or not self.install_path or not can_download(self.update_candidate)
                or any(p.active or p.discovering for p in self.panels)):
            return
        artifact = filedialog.askopenfilename(parent=self.root, title="選擇原始 GitHub Artifact ZIP",
                                               filetypes=[("ZIP", "*.zip")])
        if not artifact:
            return
        parent = filedialog.askdirectory(parent=self.root, title="選擇安裝準備與備份目錄")
        if not parent:
            return
        if not messagebox.askyesno("備份並準備安裝",
                "重新驗證新版、複製目前 App 至獨立備份目錄。"
                "不替換 App、不修改任務紀錄；完成後由你手動安裝。確定？"):
            return
        if any(p.active or p.discovering for p in self.panels):
            return
        try:
            self.save()
        except OSError:
            messagebox.showerror("儲存失敗", "請先確認設定能正常保存")
            return
        candidate = dict(self.update_candidate)
        info, source = dict(self.build_info), self.install_path
        self.update_pending = self.preparing = True
        for button in (self.update_button, self.download_button, self.verify_button,
                       self.transfer_button, self.prepare_button):
            button.set_enabled(False)
        self.update_status.set("重新驗證新版並備份舊 App…")
        def worker():
            try:
                path = prepare_update(artifact, parent, candidate, source, info)
                message = "安裝準備完成（未安裝）；請閱讀目錄內指引：" + str(path)
            except ValueError as exc:
                message = "安裝準備失敗：" + str(exc)
            except Exception:
                message = "安裝準備失敗；請檢查磁碟空間及備份目錄權限"
            self.update_events.put((message, candidate))
        threading.Thread(target=worker, daemon=False).start()

    def add(self, config=None):
        panel = ProjectPanel(self, config or new_project())
        self.panels.append(panel)
        self.tabs.add(panel.frame, text="新專案")
        self.refresh_tab(panel)
        self.tabs.select(panel.frame)

    def refresh_tab(self, panel):
        if panel not in self.panels:
            return
        repo = panel.config()["repo"] or "新專案"
        prefix = "✓ " if panel.ready else "● " if panel.active else ""
        self.tabs.tab(panel.frame, text=prefix + repo.split("/")[-1])

    def show_overview(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("專案監控總覽")
        dialog.geometry("820x360")
        view = ttk.Treeview(dialog, columns=("repo", "branch", "status"), show="headings")
        for key, label, width in (("repo", "專案", 200), ("branch", "分支", 170),
                                  ("status", "目前狀態", 400)):
            view.heading(key, text=label)
            view.column(key, width=width)
        scroll = ttk.Scrollbar(dialog, orient="vertical", command=view.yview)
        view.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        view.pack(side="left", fill="both", expand=True)
        def refresh():
            if not dialog.winfo_exists():
                return
            current = {p.id for p in self.panels}
            for item in view.get_children():
                if item not in current:
                    view.delete(item)
            for p in self.panels:
                cfg = p.config()
                values = (cfg["repo"] or "新專案", cfg["branch"], p.status.get())
                if view.exists(p.id):
                    view.item(p.id, values=values)
                else:
                    view.insert("", "end", iid=p.id, values=values)
            dialog.after(1000, refresh)
        def select(event):
            selected = view.selection()
            if selected:
                for p in self.panels:
                    if p.id == selected[0]:
                        self.tabs.select(p.frame)
                        dialog.destroy()
                        return
        view.bind("<Double-1>", select)
        refresh()

    def remove(self):
        selected = self.tabs.select()
        panel = next((p for p in self.panels if str(p.frame) == selected), None)
        if not panel or not messagebox.askyesno("移除專案", "停止監控並移除此專案？"):
            return
        if panel.active and panel.active.get("_mode") == "agent":
            panel.stop()
            messagebox.showinfo("Agent 停止中", "請等待 Agent 停止後再移除分頁。")
            return
        panel.stop()
        self.panels.remove(panel)
        self.tabs.forget(panel.frame)
        panel.frame.destroy()
        if not self.panels:
            self.add()
        self.save_ui()

    def save(self):
        save_projects(self.config_path, [p.config() for p in self.panels])
        for p in self.panels:
            self.refresh_tab(p)

    def save_ui(self):
        try:
            self.save()
        except OSError as exc:
            messagebox.showerror("儲存失敗", str(exc))

    def stop_all(self):
        for p in self.panels:
            p.stop()

    def enable_tray(self):
        if self.tray.start():
            self.tray_status.set("正在啟用" + self.tray_name + "…")
        else:
            self.tray_status.set(self.tray_name + "不支援；使用最小化")

    def handle_tray(self):
        for event in self.tray.drain():
            if event == "ready":
                self.tray_status.set(self.tray_name + "已啟動")
            elif event in {"unavailable", "closed"}:
                self.tray_status.set(self.tray_name + "未運作；仍可從" +
                                     ("Dock" if self.native_menu else "工作列") + "恢復")
            elif event == "show":
                self.root.deiconify()
                self.root.lift()
            elif event == "stop":
                self.root.deiconify()
                self.stop_all()
            elif event == "quit":
                self.root.deiconify()
                self.close()
                return False
        return True

    def drain(self):
        if not self.handle_tray():
            # close() may have declined to exit while an Agent is cleaning up.
            try:
                if not self.root.winfo_exists():
                    return
            except tk.TclError:
                return
        self.drain_update()
        if not self.finish_install():
            return
        for p in self.panels:
            p.drain()
        active = sum(p.active is not None for p in self.panels)
        ready = sum(p.ready for p in self.panels)
        self.overview.set(f"專案 {len(self.panels)} 個｜活躍 {active} 個（CI 就緒 {ready} 個）")
        if self.native_menu:
            self.tray.set_counts(len(self.panels), active, ready)
        self.sync_prepare_button()
        self.root.after(200, self.drain)

    def close(self):
        if self.handoff_pending:
            messagebox.showinfo("更新準備中", "請等待獨立更新器準備完成後再結束程式。")
            return
        if self.preparing:
            messagebox.showinfo("備份進行中", "請等待備份與驗證完成後再結束程式。")
            return
        if self.download_cancel is not None:
            self.cancel_download()
            messagebox.showinfo("下載停止中", "請等下載清理完成後再結束程式。")
            return
        if any(p.active for p in self.panels):
            choice = messagebox.askyesnocancel("監控仍在進行",
                "是：最小化並繼續監控\n否：結束程式\n取消：返回")
            if choice is None:
                return
            if choice:
                self.root.iconify()
                return
        if any(p.active and p.active.get("_mode") == "agent" for p in self.panels):
            for p in self.panels:
                if p.active and p.active.get("_mode") == "agent":
                    p.stop()
            messagebox.showinfo("Agent 停止中", "請等待 Agent 停止完成後再結束程式。")
            return
        try:
            self.save()
        except OSError as exc:
            if not messagebox.askyesno("儲存失敗", f"{exc}\n仍要離開？"):
                return
        for p in self.panels:
            p.stop(record=False)
        self.tray.close()
        self.root.destroy()

def self_test():
    """Verify frozen runtime components without network, display or user files."""
    read_build_info()
    context = bundled_context()
    if not context.check_hostname or not context.get_ca_certs():
        raise RuntimeError("Bundled TLS trust store unavailable")
    tcl = tk.Tcl()
    if not tcl.eval("info patchlevel"):
        raise RuntimeError("Tcl unavailable")
    with sqlite3.connect(":memory:") as db:
        if db.execute("SELECT 1").fetchone() != (1,):
            raise RuntimeError("SQLite unavailable")
    if parse_status("[AUTO:WAIT_CI]") != "WAIT_CI":
        raise RuntimeError("Status parser unavailable")
    # Frozen Windows builds include the native tray backend. Linux backend
    # import requires a desktop DISPLAY, so it is not part of headless smoke.
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        import pystray
        from PIL import Image
        if not pystray.Icon.HAS_MENU or not Image:
            raise RuntimeError("Windows tray backend unavailable")
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        from mac_menu import load_cocoa
        appkit, _, _ = load_cocoa()
        if not appkit.NSStatusBar:
            raise RuntimeError("macOS status bar backend unavailable")
    return 0

def verify_build(expected):
    """Headless smoke test plus exact CI build identity, no user data writes."""
    if not SHA.fullmatch(expected) or read_build_info().get("commit") != expected:
        return 1
    return self_test()

def run_desktop(home=None):
    """Hold the per-user lock before reading settings until the GUI exits."""
    with ExitStack() as stack:
        try:
            stack.enter_context(desktop_lock(home))
        except DesktopBusy:
            root = tk.Tk()
            root.withdraw()
            try:
                messagebox.showwarning("CI-AutoPilot 無法啟動",
                    "CI-AutoPilot 可能已在執行，或本機排他鎖無法取得。"
                    "請先從 Dock／工作列返回原視窗，或完全退出原程式後再試。",
                    parent=root)
            finally:
                root.destroy()
            return 1
        root = tk.Tk()
        App(root)
        root.mainloop()
    return 0

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--run-offline-update":
        from update_helper import run_helper, restart_verified
        try:
            pid = int(sys.argv[3])
        except ValueError:
            sys.exit(2)
        code = run_helper(sys.argv[2], pid)
        root = tk.Tk()
        root.withdraw()
        try:
            directory = "\n更新器目錄：" + str(Path(sys.argv[2]).parent)
            if code == 0:
                if messagebox.askyesno("CI-AutoPilot 更新完成",
                        "更新及離線健康檢查完成。是否立即開啟新版？"
                        "\n不會自動恢復監控；舊版備份請暫時保留。" + directory,
                        parent=root):
                    try:
                        restart_verified(sys.argv[2])
                    except Exception:
                        messagebox.showwarning("新版啟動未確認",
                            "無法重新驗證或啟動新版；請保留備份並手動檢查。"
                            + directory, parent=root)
            else:
                messagebox.showwarning("CI-AutoPilot 更新未確認成功",
                    "請檢查 result.json 與復原紀錄，不要直接重試。"
                    + directory, parent=root)
        finally:
            root.destroy()
        sys.exit(code)
    if len(sys.argv) == 3 and sys.argv[1] == "--updater-self-test":
        import update_helper
        sys.exit(verify_build(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--verify-build":
        sys.exit(verify_build(sys.argv[2]))
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if sys.argv[1:] == ["--tls-self-test"]:
        sys.exit(tls_self_test())
    sys.exit(run_desktop())
