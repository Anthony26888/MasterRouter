"""Cửa sổ mô phỏng 3D theo từng dòng G-code: dao lên/xuống/ra/vào thật."""

from __future__ import annotations

import bisect
import queue
import threading
import tkinter as tk
from tkinter import ttk
from typing import List, Optional

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Circle as MplCircle
from matplotlib.patches import Polygon as MplPolygon
from mpl_toolkits.mplot3d.art3d import Line3DCollection
from shapely.geometry import Polygon
from shapely.ops import triangulate

from core.coordinates import work_area_bounds
from core.gcode_parser import ParsedProgram
from core.machine_state import get_home
from core.models import Entity, Params
from core.simulation import (
    Keyframe,
    Sample,
    SimConfig,
    SimulationResult,
    board_outline_from_entities,
    board_shape,
    simulate,
)
from ui.icons import icon
from ui.theme import FONT_BADGE, FONT_BOLD, MONO, PALETTE, create_card, icon_button
from ui.theme import apply as apply_theme


def advance_index(times: List[float], index: int, accumulated: float,
                  speed: float, tick: float = 0.06) -> "tuple[int, float]":
    """Tính sample kế tiếp khi phát; luôn tiến ít nhất 1 sample.

    ``accumulated`` là thời gian ảo tích luỹ (không bị mất khi gặp sample
    trùng timestamp). Trả về (index_mới, accumulated_mới).
    """
    accumulated += tick * max(0.0, float(speed))
    target = bisect.bisect_right(times, accumulated) - 1
    return max(index + 1, target), accumulated


class Sim3DWindow(tk.Toplevel):
    """Animated 3D preview synchronized with the program's own code lines."""

    def __init__(self, master: tk.Misc, program: ParsedProgram, params: Params,
                 text: str = "", entities: Optional[List[Entity]] = None):
        super().__init__(master)
        apply_theme(self)
        self.configure(bg=PALETTE["bg"])
        self.title("Mô phỏng 3D - chạy theo dòng G-code")
        self.geometry("1480x880")
        self.minsize(1120, 720)
        self.program = program
        self.params = params
        self.entities = entities or []
        self.lines: List[str] = text.splitlines()

        self.result: Optional[SimulationResult] = None
        self.samples: List[Sample] = []
        self.times: List[float] = []
        self.keyframes: List[Keyframe] = []
        self.line_to_sample: dict[int, int] = {}
        self.lines_with_moves: List[int] = []
        self.index = 0
        self._play_index = 0
        self.current_time = 0.0
        self.playing = False
        self.speed = tk.DoubleVar(value=1.0)
        self._accumulated_time = 0.0
        self._queue: queue.Queue = queue.Queue()
        self._error: Optional[str] = None
        self._job: Optional[str] = None
        self._closing = False
        self._updating_scale = False
        self._highlighted_line: Optional[int] = None
        self._rapid_path = (np.array([]), np.array([]), np.array([]))
        self._max_z = 6.0
        self._view = (35.0, -60.0)
        self._view_initialized = False
        self.play_button: Optional[ttk.Button] = None
        self._spin_angle = 0.0
        self._home_marker: Optional[tuple] = None
        self._spin_start_index: Optional[int] = None
        self._spin_end_index: Optional[int] = None
        self._icons: dict[str, object] = {}
        self._dynamic_artists: list[object] = []
        self._scene_ready = False
        self._follow_tool = tk.BooleanVar(value=False)
        self.show_paths = tk.BooleanVar(value=True)
        self.show_work_area = tk.BooleanVar(value=True)
        self._camera_mode = "standard"
        self._user_zoomed = False
        self.mode_2d = tk.BooleanVar(value=False)
        self.ax2 = None

        self._build_controls()
        self._build_code_panel()
        self._build_canvas()
        self._draw_empty("Đang chuẩn bị mô phỏng...")

        threading.Thread(target=self._worker, daemon=True).start()
        self.after(80, self._poll)

    # ----------------------------------------------------------------- layout

    def _icon(self, name: str, size: int = 20, color: str = "ink"):
        key = (name, size, color)
        image = self._icons.get(key)
        if image is None:
            image = icon(name, size, color)
            self._icons[key] = image
        return image

    def _build_controls(self) -> None:
        controls = create_card(self, padding=(12, 10))
        controls.configure(width=300)
        controls.pack(side="left", fill="y", padx=(10, 6), pady=10)
        controls.pack_propagate(False)

        head = ttk.Frame(controls, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(
            head, image=self._icon("view_in_ar", 20, "accent"),
            background=PALETTE["panel"],
        ).pack(side="left", padx=(0, 8))
        ttk.Label(head, text="MÔ PHỎNG 3D", style="Header.TLabel").pack(side="left")

        # Card điều khiển phát: prev | play/pause | next | quay lại.
        play_card = create_card(controls, padding=(8, 8), bg=PALETTE["surface"])
        play_card.pack(fill="x", pady=(0, 8))
        bar = ttk.Frame(play_card, style="Surface.TFrame")
        bar.pack(fill="x")
        for col in range(4):
            bar.columnconfigure(col, weight=1)

        icon_button(
            bar, self._icon("prev_step", 18, "ink"),
            self.previous_line, "Dòng trước", style="Secondary.TButton",
        ).grid(row=0, column=0, sticky="ew", padx=2)
        self.play_image = self._icon("play", 20, "white")
        self.pause_image = self._icon("pause", 20, "white")
        self.play_button = icon_button(
            bar, self.play_image, self.toggle_play, "Phát / Tạm dừng",
            style="Accent.TButton",
        )
        self.play_button.grid(row=0, column=1, sticky="ew", padx=2)
        icon_button(
            bar, self._icon("next_step", 18, "ink"),
            self.next_line, "Dòng kế tiếp", style="Secondary.TButton",
        ).grid(row=0, column=2, sticky="ew", padx=2)
        icon_button(
            bar, self._icon("replay", 18, "accent"),
            self.replay, "Quay lại từ đầu", style="Secondary.TButton",
        ).grid(row=0, column=3, sticky="ew", padx=2)

        # Thanh tốc độ + nhãn số + progress.
        speed_row = ttk.Frame(play_card, style="Surface.TFrame")
        speed_row.pack(fill="x", pady=(8, 2))
        ttk.Label(speed_row, text="Tốc độ", background=PALETTE["surface"]).pack(side="left")
        self.speed_label = ttk.Label(
            speed_row, text="1x", foreground=PALETTE["accent"],
            background=PALETTE["surface"], font=FONT_BOLD,
        )
        self.speed_label.pack(side="right")
        ttk.Scale(
            play_card, from_=1, to=200, orient="horizontal", variable=self.speed,
            command=self._speed_changed,
        ).pack(fill="x")
        self.progress = ttk.Progressbar(play_card, length=240, mode="determinate")
        self.progress.pack(fill="x", pady=(6, 0))

        # Card trục chính: đèn + trạng thái + số vòng/phút.
        indicator = create_card(controls, padding=(10, 8), bg=PALETTE["surface"])
        indicator.pack(fill="x", pady=(0, 8))
        self.led = tk.Canvas(
            indicator, width=28, height=28, highlightthickness=0,
            bg=PALETTE["surface"],
        )
        self.led.pack(side="left", padx=(0, 10))
        self._led_item = self.led.create_oval(
            4, 4, 24, 24, fill="#c92a2a", outline="#7a1a1a", width=2
        )
        text_col = ttk.Frame(indicator, style="Surface.TFrame")
        text_col.pack(side="left", fill="x", expand=True)
        self.spindle_text = tk.StringVar(value="Trục chính dừng")
        ttk.Label(
            text_col, textvariable=self.spindle_text, background=PALETTE["surface"],
        ).pack(anchor="w")
        self.rpm_var = tk.StringVar(value="0 vòng/ph")
        ttk.Label(
            text_col, textvariable=self.rpm_var, font=(FONT_BOLD[0], 13, "bold"),
            foreground=PALETTE["accent"], background=PALETTE["surface"],
        ).pack(anchor="w")

        # Card thông tin tiến trình theo dòng code.
        info_card = create_card(controls, padding=(10, 8), bg=PALETTE["surface"])
        info_card.pack(fill="x", pady=(0, 8))
        ttk.Label(
            info_card, text="THÔNG SỐ CHẠY DAO", font=FONT_BADGE,
            foreground=PALETTE["muted"], background=PALETTE["surface"],
        ).pack(anchor="w", pady=(0, 4))
        self.info = tk.StringVar(value="Đang tính toán...")
        ttk.Label(
            info_card, textvariable=self.info, foreground=PALETTE["ink"],
            background=PALETTE["surface"], justify="left", wraplength=250,
        ).pack(anchor="w")

        # Card góc nhìn & hiển thị
        cam_card = create_card(controls, padding=(10, 8), bg=PALETTE["surface"])
        cam_card.pack(fill="x", pady=(0, 10))
        ttk.Label(
            cam_card, text="GÓC NHÌN & HIỂN THỊ", font=FONT_BADGE,
            foreground=PALETTE["muted"], background=PALETTE["surface"],
        ).pack(anchor="w", pady=(0, 6))
        camera_bar = ttk.Frame(cam_card, style="Surface.TFrame")
        camera_bar.pack(fill="x")
        self.mode_button = icon_button(
            camera_bar, self._icon("view_2d", 17, "accent"),
            self.toggle_mode, "Chuyển mô phỏng 2D / 3D",
            style="Secondary.TButton", text="2D", compound="left",
        )
        self.mode_button.pack(side="left", padx=(0, 3))
        self.view3d_button = icon_button(
            camera_bar, self._icon("view_3d", 17, "accent"),
            self.standard_view, "Góc nhìn 3D chuẩn", style="Secondary.TButton",
        )
        self.view3d_button.pack(side="left", padx=2)
        self.top_button = icon_button(
            camera_bar, self._icon("top_view", 17, "accent"),
            self.top_view, "Nhìn thẳng từ trên xuống", style="Secondary.TButton",
        )
        self.top_button.pack(side="left", padx=2)
        self.follow_button = icon_button(
            camera_bar, self._icon("follow_tool", 17, "muted"),
            self.toggle_follow, "Bám theo mũi dao", style="Secondary.TButton",
        )
        self.follow_button.pack(side="left", padx=2)
        self.paths_button = icon_button(
            camera_bar, self._icon("paths", 17, "accent"),
            self.toggle_paths, "Ẩn/hiện đường dao + vệt phay", style="ToggleOn.TButton",
        )
        self.paths_button.pack(side="left", padx=2)
        self.work_area_button = icon_button(
            camera_bar, self._icon("map", 17, "accent"),
            self.toggle_work_area, "Ẩn/hiện khung làm việc X[-200,0] Y[-250,0]",
            style="ToggleOn.TButton", text="Khung", compound="left",
        )
        self.work_area_button.pack(side="left", padx=(2, 0))

        zoom_row = ttk.Frame(cam_card, style="Surface.TFrame")
        zoom_row.pack(fill="x", pady=(6, 0))
        ttk.Label(zoom_row, text="Zoom", background=PALETTE["surface"],
                  font=FONT_BADGE, foreground=PALETTE["muted"]).pack(side="left", padx=(0, 6))
        for name, text, command, tip in (
            ("zoom_in", "Phóng to", self.zoom_in, "Phóng to khung nhìn"),
            ("zoom_out", "Thu nhỏ", self.zoom_out, "Thu nhỏ khung nhìn"),
            ("zoom_fit", "Vừa khung", self.zoom_fit, "Đặt lại khung nhìn vừa vùng làm việc"),
        ):
            icon_button(
                zoom_row, self._icon(name, 16, "accent"), command, tip,
                style="Secondary.TButton", text=text, compound="left",
            ).pack(side="left", padx=1)

        close_img = self._icon("close", 16, "danger")
        icon_button(
            controls, close_img, self.destroy, "Đóng cửa sổ mô phỏng",
            style="Secondary.TButton", text="Đóng", compound="left",
        ).pack(fill="x", side="bottom")

        # Thanh tua thời gian (ẩn khỏi UI nhưng vẫn giữ để seek lập trình).
        self.time_scale = ttk.Scale(
            controls, from_=0, to=1, orient="horizontal", command=self._on_scale
        )

    def _build_code_panel(self) -> None:
        panel = create_card(self, padding=(10, 10))
        panel.pack(side="right", fill="both", expand=True, padx=(6, 10), pady=10)
        head = ttk.Frame(panel, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 6))
        ttk.Label(
            head, image=self._icon("code", 18, "accent"),
            background=PALETTE["panel"],
        ).pack(side="left", padx=(0, 8))
        ttk.Label(head, text="CHƯƠNG TRÌNH G-CODE", style="Header.TLabel").pack(side="left")

        frame = ttk.Frame(panel, style="Card.TFrame")
        frame.pack(fill="both", expand=True)
        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        scrollbar.pack(side="right", fill="y")
        self.code = tk.Text(
            frame, width=54, wrap="none", font=MONO,
            yscrollcommand=scrollbar.set,
            background=PALETTE["surface"], foreground=PALETTE["ink"],
            insertbackground=PALETTE["ink"], selectbackground=PALETTE["accent2"],
            relief="flat", padx=8, pady=6,
            highlightthickness=1, highlightbackground=PALETTE["border"],
        )
        self.code.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.code.yview)
        self.code.insert("1.0", "\n".join(self.lines) if self.lines else "(không có code)")
        self.code.configure(state="disabled")
        self.code.tag_configure(
            "current", background="#1d4ed8", foreground="#ffffff",
        )
        self.code.bind("<Button-1>", self._on_code_click)

    def _build_canvas(self) -> None:
        self.figure = Figure(figsize=(8, 7), dpi=100)
        self.figure.subplots_adjust(left=0.06, right=0.98, top=0.96, bottom=0.08)
        self.ax = self.figure.add_subplot(111, projection="3d")
        self.ax.view_init(elev=self._view[0], azim=self._view[1])
        self.ax2 = self.figure.add_subplot(111)
        self.ax2.set_aspect("equal")
        self.ax2.set_visible(False)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        self.figure.patch.set_facecolor(PALETTE["bg"])
        self.ax.set_facecolor(PALETTE["bg"])
        self.ax2.set_facecolor(PALETTE["bg"])
        self.canvas.get_tk_widget().pack(side="left", fill="both", expand=True)

    # ----------------------------------------------------------------- simulation thread

    def _worker(self) -> None:
        try:
            config = SimConfig(
                cell=max(0.1, float(self.params.sim_cell) or 0.5),
                tool_dia=max(0.1, float(self.params.tool_dia)),
                stock_thickness=max(0.1, float(self.params.stock_thickness) or 18.0),
                rapid_rate=max(1.0, float(self.params.rapid_rate) or 3000.0),
                home_z=max(0.0, get_home()[2]),
                default_rpm=max(0.0, float(self.params.spindle_rpm)),
                board_outline=board_outline_from_entities(self.entities),
            )
            result = simulate(
                self.program, config,
                progress=lambda done, total: self._queue.put(("progress", done, total)),
            )
            self._queue.put(("done", result))
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("error", str(exc)))

    def _poll(self) -> None:
        if not self.winfo_exists():
            return
        try:
            while True:
                message = self._queue.get_nowait()
                if message[0] == "progress":
                    self.progress["value"] = 100 * message[1] / max(1, message[2])
                elif message[0] == "done":
                    self._on_done(message[1])
                elif message[0] == "error":
                    self._error = str(message[1])
                    self.info.set(f"Lỗi mô phỏng:\n{self._error}")
                    return
        except queue.Empty:
            pass
        if self.result is None and self._error is None:
            self.after(80, self._poll)

    def _on_done(self, result: SimulationResult) -> None:
        self.result = result
        self.samples = result.samples
        self.times = result.times
        self.keyframes = result.keyframes
        self.line_to_sample = result.line_to_sample
        self.lines_with_moves = sorted(self.line_to_sample)
        self.progress["value"] = 100
        self.time_scale.configure(to=max(0.001, result.total_time))
        self._rapid_path = self._build_paths()
        if not self.samples:
            self.info.set("Không có chuyển động để mô phỏng.")
            return
        self._max_z = max(6.0, max(sample.z for sample in self.samples) + 2)
        self._home_marker = None
        self._spin_angle = 0.0
        self._scene_ready = False
        for index, sample in enumerate(self.samples):
            if sample.phase == "Khởi động trục chính":
                if self._spin_start_index is None:
                    self._spin_start_index = index
                self._spin_end_index = index
        self._seek_time(0.0)
        self.playing = False
        self._stop()
        self._update_play_icon()

    def _build_paths(self):
        """Chỉ lấy đường G0 chạy nhanh; đường cắt do _draw_cut_trace vẽ."""
        rapid = ([], [], [])

        def append(bucket, x, y, z):
            for values, value in zip(bucket, (x, y, z)):
                values.append(value)

        for sample in self.samples:
            if sample.phase in ("Về HOME", "Chờ lệnh", "Kết thúc"):
                continue
            if not sample.cutting:
                append(rapid, sample.x, sample.y, sample.z)
        for values in rapid:
            values.append(float("nan"))
        return tuple(np.array(values) for values in rapid)

    # ----------------------------------------------------------------- playback

    def _update_play_icon(self) -> None:
        if self.play_button is not None:
            image = self.pause_image if self.playing else self.play_image
            self.play_button.configure(image=image)

    def _stop(self) -> None:
        self.playing = False
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        self._update_play_icon()

    def replay(self) -> None:
        """Quay về đầu chương trình và dừng, sẵn sàng xem lại."""
        self._stop()
        self._seek_time(0.0)

    def first(self) -> None:
        self.replay()

    def last(self) -> None:
        self._stop()
        if self.result:
            self._seek_time(self.result.total_time)

    def previous_line(self) -> None:
        self._stop()
        current = self.samples[self.index].line_no if self.samples else -1
        earlier = [line for line in self.lines_with_moves if line < current]
        if earlier:
            self._jump_to_line(earlier[-1])

    def next_line(self) -> None:
        self._stop()
        current = self.samples[self.index].line_no if self.samples else -1
        later = [line for line in self.lines_with_moves if line > current]
        if later:
            self._jump_to_line(later[0])

    def toggle_play(self) -> None:
        if not self.samples:
            return
        if self.playing:
            self._stop()
            return
        self.playing = True
        if self.index >= len(self.samples) - 1:
            self._seek_index(0)
        self._accumulated_time = self.current_time
        self._update_play_icon()
        self._schedule()

    def _speed_changed(self, *_args) -> None:
        speed = int(float(self.speed.get()))
        self.speed_label.config(text=f"{speed}x")
        # Đổi tốc độ không dừng phát: tick sau dùng giá trị mới, giữ nguyên vị trí.

    def _schedule(self) -> None:
        if not self.playing:
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(60, self._advance)

    def _advance(self) -> None:
        if self._closing or not self.playing or not self.result:
            return
        self._spin_angle = (self._spin_angle + 2 * np.pi * 3.0 * 0.06) % (2 * np.pi)
        next_index, accumulated = advance_index(
            self.times, self.index, self._accumulated_time,
            float(self.speed.get()), 0.06,
        )
        self._accumulated_time = accumulated
        if next_index >= len(self.samples) - 1:
            self._stop()
            self._seek_index(len(self.samples) - 1)
            return
        self._seek_index(next_index)
        self._schedule()

    def _on_scale(self, value) -> None:
        if self._updating_scale or not self.result:
            return
        was_playing = self.playing
        if was_playing:
            self._stop()
        self._seek_time(float(value))
        if was_playing:
            self.toggle_play()

    def _seek_time(self, value: float) -> None:
        if not self.times:
            return
        index = max(0, min(len(self.samples) - 1, bisect.bisect_right(self.times, value) - 1))
        self._seek_index(index)

    def _seek_index(self, index: int) -> None:
        if not self.samples:
            return
        self.index = max(0, min(len(self.samples) - 1, index))
        self.current_time = self.times[self.index]
        self._accumulated_time = self.current_time
        self._render()

    def _jump_to_line(self, line_no: int) -> None:
        candidates = [line for line in self.lines_with_moves if line >= line_no]
        if not candidates:
            return
        target = candidates[0]
        index = self.line_to_sample[target]
        self._seek_time(self.times[index])

    def _on_code_click(self, event) -> None:
        if not self.lines_with_moves:
            return
        position = self.code.index(f"@{event.x},{event.y}")
        line_no = int(position.split(".")[0])
        self._jump_to_line(line_no)

    # ----------------------------------------------------------------- rendering

    def _draw_empty(self, message: str) -> None:
        self.ax.clear()
        self.ax.text2D(0.5, 0.5, message, transform=self.ax.transAxes, ha="center")
        self.canvas.draw_idle()

    def _keyframe_at(self, index: int) -> Keyframe:
        positions = [frame.sample_index for frame in self.keyframes]
        position = max(0, bisect.bisect_right(positions, index) - 1)
        return self.keyframes[position]

    def toggle_mode(self) -> None:
        self.set_mode(not self.mode_2d.get())

    def set_mode(self, mode_2d: bool) -> None:
        """Chuyển giữa mô phỏng 2D (trục XY thật) và 3D."""
        self.mode_2d.set(mode_2d)
        self.ax.set_visible(not mode_2d)
        self.ax2.set_visible(mode_2d)
        self.mode_button.configure(
            text="3D" if mode_2d else "2D",
            image=self._icon("view_3d" if mode_2d else "view_2d", 17, "accent"),
        )
        for button in (self.view3d_button, self.top_button, self.follow_button):
            button.configure(state="disabled" if mode_2d else "normal")
        self._clear_dynamic()
        self._scene_ready = False
        self._user_zoomed = False
        current = self.index
        if self.result is not None:
            self._seek_index(current)
        else:
            self.canvas.draw_idle()

    def standard_view(self) -> None:
        if self.mode_2d.get():
            return
        self._camera_mode = "standard"
        self._user_zoomed = False
        self._view = (35.0, -60.0)
        self.ax.view_init(elev=self._view[0], azim=self._view[1])
        self._relim()
        self.canvas.draw_idle()

    def top_view(self) -> None:
        if self.mode_2d.get():
            return
        self._camera_mode = "top"
        self._user_zoomed = False
        self._view = (90.0, -90.0)
        self.ax.view_init(elev=self._view[0], azim=self._view[1])
        self._relim()
        self.canvas.draw_idle()

    def toggle_follow(self) -> None:
        self._follow_tool.set(not self._follow_tool.get())
        active = self._follow_tool.get()
        self.follow_button.configure(
            image=self._icon("follow_tool", 17, "accent" if active else "muted"),
            style="ToggleOn.TButton" if active else "Secondary.TButton",
        )
        self._render()

    def toggle_paths(self) -> None:
        self.show_paths.set(not self.show_paths.get())
        active = self.show_paths.get()
        self.paths_button.configure(
            image=self._icon("paths", 17, "accent" if active else "muted"),
            style="ToggleOn.TButton" if active else "Secondary.TButton",
        )
        # Toolpath nằm trong scene tĩnh → phải dựng lại theo trạng thái mới.
        self._scene_ready = False
        self._render()

    def toggle_work_area(self) -> None:
        self.show_work_area.set(not self.show_work_area.get())
        active = self.show_work_area.get()
        self.work_area_button.configure(
            image=self._icon("map", 17, "accent" if active else "muted"),
            style="ToggleOn.TButton" if active else "Secondary.TButton",
        )
        self._scene_ready = False
        self._render()

    def _relim(self) -> None:
        """Khung nhìn gồm cả vùng làm việc (không tính đường về HOME)."""
        if not self.result:
            return
        x0, y0, x1, y1 = self._view_bounds()
        pad = self._frame_pad()
        self.ax.set_xlim(x0 - pad, x1 + pad)
        self.ax.set_ylim(y0 - pad, y1 + pad)
        self.ax.set_zlim(min(-2.0, self._min_tool_z() - 1.0), self._max_z)
        dx = (x1 - x0) + 2 * pad
        dy = (y1 - y0) + 2 * pad
        self.ax.set_box_aspect((dx, dy, max(dx, dy) * 0.35))

    def _frame_pad(self) -> float:
        x0, y0, x1, y1 = self._view_bounds()
        return max(8.0, 0.08 * max(x1 - x0, y1 - y0))

    def _on_scroll(self, event) -> None:
        if self.result is None:
            return
        step = getattr(event, "step", 0)
        direction = getattr(event, "button", "")
        if step > 0 or direction == "up":
            factor = 0.85
        elif step < 0 or direction == "down":
            factor = 1.0 / 0.85
        else:
            return
        anchor = None
        if self.mode_2d.get() and event.xdata is not None and event.ydata is not None:
            anchor = (float(event.xdata), float(event.ydata))
        self._scale_view(factor, anchor)

    def _scale_view(self, factor: float, anchor: Optional[tuple] = None) -> None:
        """Phóng to/thu nhỏ khung nhìn 2D hoặc 3D theo ``factor``."""
        ax = self.ax2 if self.mode_2d.get() else self.ax
        x0, x1 = ax.get_xlim()
        y0, y1 = ax.get_ylim()
        span_x, span_y = x1 - x0, y1 - y0
        new_x, new_y = span_x * factor, span_y * factor
        if new_x < 0.5 or new_y < 0.5 or new_x > 100000.0 or new_y > 100000.0:
            return
        cx, cy = anchor if anchor else ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
        rx = (cx - x0) / span_x if span_x else 0.5
        ry = (cy - y0) / span_y if span_y else 0.5
        ax.set_xlim(cx - rx * new_x, cx - rx * new_x + new_x)
        ax.set_ylim(cy - ry * new_y, cy - ry * new_y + new_y)
        if not self.mode_2d.get():
            if self._follow_tool.get():
                self._follow_tool.set(False)
                self.follow_button.configure(
                    image=self._icon("follow_tool", 17, "muted"),
                    style="Secondary.TButton",
                )
            self._user_zoomed = True
        self.canvas.draw_idle()

    def zoom_in(self) -> None:
        self._scale_view(0.85)

    def zoom_out(self) -> None:
        self._scale_view(1.0 / 0.85)

    def zoom_fit(self) -> None:
        self._user_zoomed = False
        self._scene_ready = False
        if self.mode_2d.get():
            x0, y0, x1, y1 = self._view_bounds()
            pad = self._frame_pad()
            self.ax2.set_xlim(x0 - pad, x1 + pad)
            self.ax2.set_ylim(y0 - pad, y1 + pad)
            self._render_2d(self.samples[self.index]) if self.samples else None
        else:
            self._relim()
        self.canvas.draw_idle()

    def _min_tool_z(self) -> float:
        return min((sample.z for sample in self.samples), default=0.0)

    def _board_bounds(self):
        """Bao hình phủ kín: biên phôi/DXF hợp nhất với mọi vị trí toolpath."""
        xs = []
        ys = []
        for exterior, holes in self._board_parts():
            for ring in [exterior, *holes]:
                xs.extend(float(p[0]) for p in ring)
                ys.extend(float(p[1]) for p in ring)
        if not xs:
            nx, ny = self.result.heights.shape
            x0, y0 = self.result.x0, self.result.y0
            x1 = x0 + (nx - 1) * self.result.cell
            y1 = y0 + (ny - 1) * self.result.cell
            return x0, y0, x1, y1
        bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
        toolpath = self._toolpath_bounds()
        if toolpath is None:
            return bx0, by0, bx1, by1
        tx0, ty0, tx1, ty1 = toolpath
        return min(bx0, tx0), min(by0, ty0), max(bx1, tx1), max(by1, ty1)

    def _toolpath_bounds(self):
        """Bao hình chứa mọi vị trí dao (để mặt đen phủ kín vùng cần phay)."""
        if not self.samples:
            return None
        xs = [sample.x for sample in self.samples]
        ys = [sample.y for sample in self.samples]
        return min(xs), min(ys), max(xs), max(ys)

    def _view_bounds(self):
        """Khung nhìn: phôi hợp nhất với vùng làm việc X[-200,0] Y[-250,0]."""
        x0, y0, x1, y1 = self._board_bounds()
        wx0, wy0, wx1, wy1 = work_area_bounds()
        return min(x0, wx0), min(y0, wy0), max(x1, wx1), max(y1, wy1)

    def _draw_work_area_3d(self) -> None:
        """Vẽ khung làm việc nét đứt trên mặt đáy của mô phỏng 3D."""
        x0, y0, x1, y1 = work_area_bounds()
        z = -1.9
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        self.ax.plot(
            [p[0] for p in corners], [p[1] for p in corners],
            [z] * len(corners), color="#2563eb", linestyle="--",
            linewidth=1.4, zorder=-2,
        )
        self.ax.text(x0, y1, z + 0.5,
                     f"Khung làm việc X[{x0:g},{x1:g}] Y[{y0:g},{y1:g}]",
                     color="#2563eb", fontsize=8, zorder=-2)

    def _draw_work_area_2d(self) -> None:
        x0, y0, x1, y1 = work_area_bounds()
        self.ax2.add_patch(MplPolygon(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            closed=True, fill=False, linestyle="--",
            edgecolor="#2563eb", linewidth=1.2, zorder=1,
        ))

    def _clear_dynamic(self) -> None:
        for artist in self._dynamic_artists:
            try:
                artist.remove()
            except (ValueError, AttributeError, NotImplementedError):
                pass
        self._dynamic_artists = []

    def _add(self, artist) -> None:
        self._dynamic_artists.append(artist)
        return artist

    def _render(self) -> None:
        if not self.samples or self.result is None:
            return
        sample = self.samples[self.index]
        if self.mode_2d.get():
            self._render_2d(sample)
        else:
            self._render_3d(sample)
        self._update_panel(sample)

    def _render_3d(self, sample: Sample) -> None:
        # Giữ góc nhìn người dùng đang xoay.
        if self._view_initialized:
            self._view = (float(self.ax.elev), float(self.ax.azim))
        else:
            self._view_initialized = True
            self.ax.view_init(elev=self._view[0], azim=self._view[1])

        if not self._scene_ready:
            self._build_scene()
            self._scene_ready = True

        self._clear_dynamic()
        if self.index > 0:
            previous = self.samples[self.index - 1]
            self._add(self.ax.plot(
                [previous.x, sample.x], [previous.y, sample.y],
                [previous.z, sample.z], color="#22d3ee", linewidth=2.6, zorder=6,
            )[0])
        self._draw_cut_trace(sample)
        spin = self._spin_angle if sample.spindle else 0.0
        self._draw_tool(sample, spin)
        self._draw_home_marker()

        if self._follow_tool.get():
            span = max(6.0, float(self.params.tool_dia) * 4.0)
            self.ax.set_xlim(sample.x - span, sample.x + span)
            self.ax.set_ylim(sample.y - span, sample.y + span)
            self.ax.set_zlim(min(-2.0, sample.z - span), self._max_z)
            self.ax.set_box_aspect((1.0, 1.0, 0.35))
        else:
            if not self._user_zoomed:
                self._relim()
        self.canvas.draw_idle()

    def _update_panel(self, sample: Sample) -> None:
        self._updating_scale = True
        self.time_scale.set(self.current_time)
        self._updating_scale = False
        self._highlight(sample.line_no)
        state = "CẮT" if sample.cutting else "G0 CHẠY NHANH"
        command = (
            self.lines[sample.line_no - 1].strip()
            if 0 < sample.line_no <= len(self.lines) else ""
        )
        displayed_rpm = self._displayed_rpm(sample)
        self.led.itemconfig(
            self._led_item,
            fill="#2f9e44" if sample.spindle else "#c92a2a",
            outline="#1b6b31" if sample.spindle else "#7a1a1a",
        )
        self.spindle_text.set(
            "Trục chính đang quay" if sample.spindle else "Trục chính dừng"
        )
        self.rpm_var.set(f"{int(displayed_rpm)} vòng/ph")
        spindle_state = (
            f"QUAY (M3/M4) - S{int(sample.rpm)} vòng/ph"
            if sample.spindle and sample.rpm
            else ("QUAY" if sample.spindle else "DỪNG (M5)")
        )
        self.info.set(
            f"Pha: {sample.phase}\n"
            f"Dòng {sample.line_no}: {command[:52]}\n"
            f"Trạng thái: {state}\n"
            f"Trục chính: {spindle_state}\n"
            f"X={sample.x:.2f}  Y={sample.y:.2f}  Z={sample.z:.2f}\n"
            f"F={sample.feed:.0f} mm/ph\n"
            f"Thời gian: {self.current_time:.1f}s / {self.result.total_time:.1f}s\n"
            f"Đường cắt: {self.result.cut_length:.1f} mm\n"
            f"Ước tính: {self.result.estimated_minutes:.2f} phút"
        )

    # ---------------------------------------------------------- 2D top-down mode

    def _build_scene_2d(self) -> None:
        """Nền chữ nhật xám nhạt phủ kín vùng dao + trục X/Y/Z ở góc."""
        self.ax2.clear()
        self.ax2.set_facecolor(PALETTE["bg"])
        x0, y0, x1, y1 = self._view_bounds()
        self.ax2.add_patch(MplPolygon(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            closed=True, facecolor=PALETTE["surface2"],
            edgecolor="none", zorder=1,
        ))
        if self.show_work_area.get():
            self._draw_work_area_2d()
        if self.show_paths.get():
            self.ax2.plot(
                self._rapid_path[0], self._rapid_path[1],
                color="#8fa3b8", linewidth=0.8, linestyle="--",
                alpha=0.55, zorder=2,
            )
        x0, y0, x1, y1 = self._view_bounds()
        pad = self._frame_pad()
        span = min(x1 - x0, y1 - y0) * 0.15
        bx, by = x0 - pad * 0.6, y0 - pad * 0.6
        self.ax2.annotate("", xy=(bx + span, by), xytext=(bx, by),
                          arrowprops={"color": "#4b8bbe", "arrowstyle": "->", "lw": 1.5})
        self.ax2.text(bx + span, by, "X", color="#4b8bbe", fontsize=9)
        self.ax2.annotate("", xy=(bx, by + span), xytext=(bx, by),
                          arrowprops={"color": "#66a35f", "arrowstyle": "->", "lw": 1.5})
        self.ax2.text(bx, by + span, "Y", color="#66a35f", fontsize=9)
        self.ax2.text(bx, by, "Z", color="#c26a5a", fontsize=8, va="bottom")
        self.ax2.set_aspect("equal")
        self.ax2.set_xlim(x0 - pad, x1 + pad)
        self.ax2.set_ylim(y0 - pad, y1 + pad)
        self.ax2.set_xticks([])
        self.ax2.set_yticks([])
        for spine in self.ax2.spines.values():
            spine.set_visible(False)

    def _render_2d(self, sample: Sample) -> None:
        if not self._scene_ready:
            self._build_scene_2d()
            self._scene_ready = True
        self._clear_dynamic()
        if self.show_paths.get():
            previous: Optional[Sample] = None
            for index in range(self.index + 1):
                current = self.samples[index]
                if previous is not None and current.cutting and previous.cutting:
                    self.ax2.plot(
                        [previous.x, current.x], [previous.y, current.y],
                        color="#9a3412", linewidth=1.6, zorder=3,
                    )
                previous = current
        radius = max(0.1, float(self.params.tool_dia) / 2.0)
        face = "#ef4444" if sample.cutting and sample.z < 0.5 else "#94a3b8"
        circle = MplCircle((sample.x, sample.y), radius,
                           facecolor=face, edgecolor="#ffffff",
                           linewidth=0.8, zorder=5)
        self.ax2.add_patch(circle)
        self._add(circle)
        if self._home_marker is None:
            home = next(
                (s for s in reversed(self.samples) if s.phase == "Về HOME"),
                None,
            )
            if home is not None:
                self._home_marker = (home.x, home.y, home.z)
        if self._home_marker is not None:
            hx, hy, _ = self._home_marker
            self._add(self.ax2.plot(
                [hx], [hy], marker="^", color="#2563eb", markersize=7, zorder=4,
            )[0])
        self.canvas.draw_idle()

    # ---------------------------------------------------------- flat stock plane

    def _board_parts(self):
        outline = self.result.board_outline if self.result else []
        parts = board_shape(outline) if outline else []
        if parts:
            return parts
        nx, ny = self.result.heights.shape
        x0, y0 = self.result.x0, self.result.y0
        x1 = x0 + (nx - 1) * self.result.cell
        y1 = y0 + (ny - 1) * self.result.cell
        return [([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [])]

    def _draw_backdrop(self) -> None:
        """Mặt đế xám nhạt + 3 đường trục X/Y/Z (không lưới, không viền)."""
        x0, y0, x1, y1 = self._view_bounds()
        pad = self._frame_pad()
        bx0, by0 = x0 - pad, y0 - pad
        bx1, by1 = x1 + pad, y1 + pad
        z_floor = -2.0
        self.ax.plot_surface(
            np.array([[bx0, bx1], [bx0, bx1]]),
            np.array([[by0, by0], [by1, by1]]),
            np.full((2, 2), z_floor),
            color=PALETTE["surface2"], shade=False, linewidth=0,
            antialiased=False, zorder=-5,
        )
        axis_len = min(bx1 - bx0, by1 - by0) * 0.25
        self.ax.plot([bx0, bx0 + axis_len], [by0, by0], [z_floor, z_floor],
                     color="#4b8bbe", linewidth=1.8, zorder=-3)
        self.ax.text(bx0 + axis_len + 1.0, by0, z_floor, "X",
                     color="#4b8bbe", fontsize=10, zorder=-3)
        self.ax.plot([bx0, bx0], [by0, by0 + axis_len], [z_floor, z_floor],
                     color="#66a35f", linewidth=1.8, zorder=-3)
        self.ax.text(bx0, by0 + axis_len + 1.0, z_floor, "Y",
                     color="#66a35f", fontsize=10, zorder=-3)
        self.ax.plot([bx0, bx0], [by0, by0], [z_floor, z_floor + axis_len * 0.5],
                     color="#c26a5a", linewidth=1.8, zorder=-3)
        self.ax.text(bx0, by0, z_floor + axis_len * 0.5 + 1.0, "Z",
                     color="#c26a5a", fontsize=10, zorder=-3)

    def _build_scene(self) -> None:
        """Mặt phôi phẳng Z=0 đúng biên dạng DXF + toolpath (nếu bật)."""
        self.ax.clear()
        self.ax.computed_zorder = False
        self._draw_backdrop()
        if self.show_work_area.get():
            self._draw_work_area_3d()
        self._board_polygons = []
        for exterior, holes in self._board_parts():
            polygon = Polygon(exterior, holes).buffer(0)
            self._board_polygons.append(polygon)
            for triangle in triangulate(polygon):
                coords = list(triangle.exterior.coords)
                if len(coords) >= 4:
                    self.ax.plot_surface(
                        np.array([p[0] for p in coords[:3]]).reshape(1, 3),
                        np.array([p[1] for p in coords[:3]]).reshape(1, 3),
                        np.zeros((1, 3)),
                        color="#d9b382", shade=False, linewidth=0,
                        antialiased=False, zorder=1,
                    )

        if self.show_paths.get():
            # Chỉ giữ G0 chạy nhanh; đường cắt được tô một màu cam duy nhất
            # theo tiến trình trong _draw_cut_trace (không vẽ lớp trắng nền).
            self.ax.plot(
                self._rapid_path[0], self._rapid_path[1], self._rapid_path[2],
                color="#8fa3b8", linewidth=0.8, linestyle="--", alpha=0.55, zorder=3,
            )
        self._draw_scale()
        self.ax.set_xlabel("X", labelpad=2, color="#4b8bbe")
        self.ax.set_ylabel("Y", labelpad=2, color="#66a35f")
        self.ax.set_zlabel("Z", labelpad=2, color="#c26a5a")
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        self.ax.set_zticks([])
        self.ax.grid(False)
        for axis in (self.ax.xaxis, self.ax.yaxis, self.ax.zaxis):
            axis.pane.set_visible(False)
            axis.line.set_visible(False)

    def _draw_cut_trace(self, sample: Sample) -> None:
        """Tô đường đã cắt trên mặt phẳng (không tạo hốc/rãnh lõm)."""
        if not self.show_paths.get():
            return
        segments = []
        previous: Optional[Sample] = None
        for index in range(self.index + 1):
            current = self.samples[index]
            if (previous is not None and previous.cutting
                    and current.cutting):
                segments.append([
                    (previous.x, previous.y, 0.01), (current.x, current.y, 0.01),
                ])
            previous = current
        if not segments:
            return
        collection = Line3DCollection(
            segments, colors="#7c3f00", linewidths=1.5, zorder=4,
        )
        self.ax.add_collection3d(collection)
        self._add(collection)

    def _draw_scale(self) -> None:
        """Thang đo 5 mm đặt sát mép dưới-trái của phôi, trong khung nhìn."""
        x0, y0, _, _ = self._board_bounds()
        scale_z = 0.01
        self.ax.plot(
            [x0, x0 + 5.0], [y0, y0], [scale_z, scale_z],
            color="#e9ecef", linewidth=2.2, zorder=9,
        )
        self.ax.text(
            x0 + 5.2, y0, scale_z, "5 mm",
            color="#e9ecef", fontsize=8, zorder=9,
        )

    def _draw_home_marker(self) -> None:
        if self._home_marker is None:
            home = next(
                (s for s in reversed(self.samples) if s.phase == "Về HOME"),
                None,
            )
            if home is not None:
                self._home_marker = (home.x, home.y, home.z)
        if self._home_marker is None or self._follow_tool.get():
            return
        hx, hy, hz = self._home_marker
        self._add(self.ax.scatter(
            [hx], [hy], [hz], color="#22d3ee", marker="^", s=70, zorder=7,
        ))
        self._add(self.ax.text(
            hx, hy, hz + 0.6, "HOME", color="#22d3ee", fontsize=8, zorder=7,
        ))

    def _displayed_rpm(self, sample: Sample) -> float:
        """Ramp displayed RPM from 0 to the program value during M3 spin-up."""
        target = float(sample.rpm) if sample.rpm else float(self.params.spindle_rpm)
        if not sample.spindle:
            return 0.0
        if (sample.phase == "Khởi động trục chính"
                and self._spin_start_index is not None
                and self._spin_end_index is not None
                and self._spin_end_index > self._spin_start_index):
            start_time = self.samples[self._spin_start_index].time
            end_time = self.samples[self._spin_end_index].time
            span = end_time - start_time
            if span > 1e-9:
                ratio = min(1.0, max(0.0, (self.current_time - start_time) / span))
                return target * ratio
        return target

    def _draw_tool(self, sample: Sample, spin: float = 0.0) -> None:
        """Mũi dao đơn giản: một đường dọc trục Z + điểm đánh dấu vị trí."""
        cutting = sample.cutting and sample.z < 0.5
        top = min(self._max_z - 0.2, sample.z + 4.0)
        color = "#22d3ee" if sample.spindle else "#94a3b8"
        self._add(self.ax.plot(
            [sample.x, sample.x], [sample.y, sample.y], [sample.z, top],
            color=color, linewidth=2.0, zorder=10,
        )[0])
        self._add(self.ax.scatter(
            [sample.x], [sample.y], [sample.z + 0.02],
            color="#ef4444" if cutting else "#f8fafc",
            edgecolors="#111827" if not cutting else "#450a0a",
            s=26, zorder=11,
        ))

    def _highlight(self, line_no: int) -> None:
        if self._highlighted_line == line_no:
            return
        self.code.tag_remove("current", "1.0", "end")
        if 0 < line_no <= len(self.lines):
            self.code.tag_add("current", f"{line_no}.0", f"{line_no}.end")
            self.code.see(f"{line_no}.0")
        self._highlighted_line = line_no

    def destroy(self) -> None:
        self._closing = True
        self._stop()
        super().destroy()
