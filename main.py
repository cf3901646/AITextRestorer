import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import cv2
import numpy as np
from PIL import Image, ImageTk
import os

# 启用 Windows 高 DPI 觉醒，防止高分屏下界面显示模糊
try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

class TextFixerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("NCTR Pro - 苹果风格中文变形自适应修复工具")
        self.root.configure(bg="#161617") # 苹果深空灰

        # 自适应高分屏初始窗口尺寸 (设定占屏幕 74% 宽和 70% 高 the 舒适窗口，并在大屏幕下自动居中)
        try:
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
            win_w = int(screen_w * 0.74)
            win_h = int(screen_h * 0.70)
            start_x = int((screen_w - win_w) / 2)
            start_y = int((screen_h - win_h) / 2)
            self.root.geometry(f"{win_w}x{win_h}+{start_x}+{start_y}")
        except Exception:
            self.root.geometry("1200x800")
        
        # 获取系统 DPI 缩放比例，以便对所有的自定义 UI 物理像素进行无缝自适应 (使用原生 Windows API 更准确)
        try:
            from ctypes import windll
            hdc = windll.user32.GetDC(0)
            dpi = windll.gdi32.GetDeviceCaps(hdc, 88) # LOGPIXELSX = 88
            windll.user32.ReleaseDC(0, hdc)
            self.dpi_scale = dpi / 96.0
        except Exception:
            try:
                self.root.update_idletasks()
                self.dpi_scale = self.root.winfo_fpixels('1i') / 96.0
            except Exception:
                self.dpi_scale = 1.0
        
        # 隐藏原生标题栏，保留阴影与任务栏图标（完美无边框风格）
        self.setup_borderless_window()

        # ----------------------------------------------------
        # 1. 核心图像数据及状态 (原始分辨率)
        # ----------------------------------------------------
        self.img_orig = None            # 原始高清原图 (BGR)
        self.img_opt = None             # 优化后高清图 (BGR)
        self.img_orig_aligned = None    # 融合了全局及板块局部对齐的高清底图 (BGR)
        self.mask = None                # 高清涂抹掩膜 (0-255)
        self.mask_history = []          # 撤销历史
        self.max_history = 15

        # 板块数据：{"rect": [x, y, w, h], "label": "板块 1"} (大图尺寸坐标)
        self.blocks = []
        self.active_block_idx = -1      # 当前选中的/正在编辑的板块索引
        self.resizing_handle = None     # 正在拖拽的控制手柄 ("nw", "n", "ne", "e", "se", "s", "sw", "w", "move")
        self.drag_offset_x = 0          # 拖动移动时的偏移量
        self.drag_offset_y = 0

        # ----------------------------------------------------
        # 2. 界面自适应渲染缓存 (显示尺寸，零延迟刷新)
        # ----------------------------------------------------
        self.disp_opt = None            # 缩放后的优化图
        self.disp_orig_aligned = None   # 缩放后的对齐原图
        self.disp_mask = None           # 缩放后的 Mask 缓存
        self.disp_blended = None        # 缩放后的实时混合结果缓存
        
        self.disp_width = 800
        self.disp_height = 600
        self.image_on_canvas = None     # Canvas Image 对象 ID
        self.drag_rect_id = None        # 初始化拖拽矩形 ID，防止板块模式下鼠标按下时出现 AttributeError 崩溃！

        # ----------------------------------------------------
        # 3. 参数与模式
        # ----------------------------------------------------
        self.brush_size = 22
        self.feather_size = 8
        self.zoom_ratio = 1.0
        self.zoom_scale = 1.0           # 缩放系数 (1.0 = 100%)
        self.zoom_fit_ratio = 1.0       # 基础自适应缩放比例
        self.show_compare_orig = False  # 是否正在对比原图
        self.offset_x = 0
        self.offset_y = 0
        
        self.tool_mode = "draw"         # "draw", "erase", "block"
        
        self.last_paint_x = 0
        self.last_paint_y = 0
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.throttle_threshold_sq = 4  # 鼠标移动微调节流阈值

        # 性能优化：防抖定时器ID
        self._zoom_debounce_id = None
        self._resize_debounce_id = None
        self._cached_blended_full = None  # 缓存全图融合结果，避免重复计算

        # ----------------------------------------------------
        # 4. 创建 UI 界面
        # ----------------------------------------------------
        self.setup_styles()
        self.create_widgets()
        self.bind_events()
        
        self.update_status("就绪。请导入原始照片和优化照片开始修复。")

    def setup_styles(self):
        """配置符合苹果系统风格的极简、低饱和度、大圆角暗色主题"""
        style = ttk.Style()
        style.theme_use("clam")
        
        # 全局底色配置
        style.configure(".", background="#161617", foreground="#f5f5f7")
        
        # 扁平化圆角风格的按钮
        style.configure("TButton", 
                        background="#2c2c2e", 
                        foreground="#f5f5f7", 
                        bordercolor="#3a3a3c", 
                        lightcolor="#2c2c2e", 
                        darkcolor="#2c2c2e",
                        font=("Segoe UI", 10), 
                        padding=8)
        style.map("TButton",
                  background=[("active", "#0A84FF"), ("pressed", "#0066cc"), ("disabled", "#1c1c1e")],
                  foreground=[("active", "#ffffff"), ("disabled", "#8e8e93")],
                  bordercolor=[("active", "#0A84FF"), ("disabled", "#2c2c2e")])

        # 苹果经典亮蓝色主动作按钮
        style.configure("Primary.TButton", 
                        background="#0A84FF", 
                        foreground="#ffffff",
                        bordercolor="#30d158", # 精致点缀
                        font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton",
                  background=[("active", "#30d158"), ("pressed", "#0066cc")]) # 悬浮变翠绿，极其生动

        style.configure("TLabel", background="#161617", foreground="#aeaeb2", font=("Microsoft YaHei", 9))
        style.configure("Title.TLabel", font=("Microsoft YaHei", 12, "bold"), foreground="#ffffff")
        style.configure("Header.TLabel", font=("Microsoft YaHei", 10, "bold"), foreground="#0A84FF")
        style.configure("Status.TLabel", font=("Microsoft YaHei", 9), background="#1c1c1e", foreground="#8e8e93")
        
        # 2. 动态生成精美且抗锯齿的圆形滑块与纤细轨道 (一根细线穿过一个球)
        d = int(14 * self.dpi_scale) # 调小直径，使整体更加精致
        if d < 10:
            d = 10
        try:
            from PIL import Image, ImageDraw, ImageTk
            
            # --- 绘制滑柄 (圆球) ---
            canvas_size = d * 4
            slider_im = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
            draw = ImageDraw.Draw(slider_im)
            
            # 绘制圆球滑柄 (主题蓝色 #0A84FF 底，白色高对比描边)
            margin = 4
            draw.ellipse(
                [margin, margin, canvas_size - margin - 1, canvas_size - margin - 1], 
                fill="#0A84FF", outline="#ffffff", width=4
            )
            
            # 高保真缩小
            slider_im = slider_im.resize((d, d), Image.Resampling.LANCZOS)
            self.slider_image = ImageTk.PhotoImage(slider_im)
            style.element_create("Horizontal.Scale.slider", "image", self.slider_image)
            
            # --- 绘制轨道 (纤细线) ---
            # 轨道容器的高度设为 d + 4，保证圆球绘制不被裁切且背景保持透明
            trough_h = d + 4
            trough_im = Image.new("RGBA", (16, trough_h), (0, 0, 0, 0)) # 完全透明背景
            draw_tr = ImageDraw.Draw(trough_im)
            line_th = max(2, int(2 * self.dpi_scale)) # 线条厚度 2 像素
            y0 = (trough_h - line_th) // 2
            # 绘制中灰色细线
            draw_tr.rectangle([0, y0, 15, y0 + line_th - 1], fill="#555558")
            
            self.trough_image = ImageTk.PhotoImage(trough_im)
            # 使用自定义图片覆盖 trough 元素，border=(2, 0, 2, 0) 保证水平方向拉伸时两端正常
            style.element_create("Horizontal.Scale.trough", "image", self.trough_image, border=(2, 0, 2, 0), sticky="ew")
            
            # 恢复极简的线+圆球布局，移除多余的外边框
            style.layout("Horizontal.TScale", [
                ('Horizontal.Scale.trough', {
                    'sticky': 'ew',
                    'children': [
                        ('Horizontal.Scale.slider', {
                            'sticky': ''
                        })
                    ]
                })
            ])
        except Exception as e:
            print("Create circular slider and trough failed:", e)

        # 3. 配置基本属性，注意 background 必须匹配以遮盖原生残存填充
        style.configure("Horizontal.TScale", 
                        background="#1c1c1e", 
                        sliderlength=d,
                        thickness=trough_h)

    def create_widgets(self):
        """搭建极具科技感的现代界面布局"""
        scale = self.dpi_scale
        title_h = int(32 * scale)
        
        # 顶部精致标题条 (高度和边距全部根据 DPI 比例缩放，确保大屏幕高分屏下正常)
        self.title_frame = tk.Frame(self.root, bg="#1c1c1e", height=title_h)
        self.title_frame.pack(fill=tk.X, side=tk.TOP)
        self.title_frame.pack_propagate(False)
        
        # Windows 风格控制按钮区域在右侧 (最小化, 最大化, 关闭)
        # 根据DPI动态缩放，单个按钮宽度为 46 * scale，整体宽度 138 * scale，高度 title_h
        canvas_w = int(138 * scale)
        self.controls_canvas = tk.Canvas(self.title_frame, bg="#1c1c1e", width=canvas_w, height=title_h, highlightthickness=0, bd=0)
        self.controls_canvas.pack(side=tk.RIGHT)
        
        # 右上角增加对比原图按钮，pack在控制按钮画布的左侧
        self.btn_compare = tk.Button(self.title_frame, text="对比原图", bg="#2c2c2e", fg="#f5f5f7",
                                     activebackground="#0A84FF", activeforeground="#ffffff",
                                     bd=0, font=("Microsoft YaHei", 9), relief=tk.FLAT, cursor="hand2")
        self.btn_compare.pack(side=tk.RIGHT, padx=12, pady=4, fill=tk.Y)
        self.btn_compare.bind("<Enter>", lambda e: self.btn_compare.config(bg="#3a3a3c"))
        self.btn_compare.bind("<Leave>", lambda e: self.btn_compare.config(bg="#2c2c2e"))
        
        btn_w = int(46 * scale)
        self.bg_min = self.controls_canvas.create_rectangle(0, 0, btn_w, title_h, fill="#1c1c1e", outline="")
        self.bg_max = self.controls_canvas.create_rectangle(btn_w, 0, btn_w * 2, title_h, fill="#1c1c1e", outline="")
        self.bg_close = self.controls_canvas.create_rectangle(btn_w * 2, 0, canvas_w, title_h, fill="#1c1c1e", outline="")
        
        # 自适应线条粗细 (DPI高时使用较饱满的线条)
        line_w = max(1, int(1.2 * scale))
        
        # 纯几何线条绘制 Windows 经典标准扁平符号，杜绝字体走样与圆角问题 (Y轴中心为 16 * scale px)
        self.sym_min = self.controls_canvas.create_line(int(18 * scale), int(16 * scale), int(28 * scale), int(16 * scale), fill="#ffffff", width=line_w)
        self.sym_max = self.controls_canvas.create_rectangle(int(64 * scale), int(11 * scale), int(74 * scale), int(21 * scale), outline="#ffffff", width=line_w)
        self.sym_max_restore = []
        
        self.sym_close_l1 = self.controls_canvas.create_line(int(110 * scale), int(11 * scale), int(120 * scale), int(21 * scale), fill="#ffffff", width=line_w)
        self.sym_close_l2 = self.controls_canvas.create_line(int(120 * scale), int(11 * scale), int(110 * scale), int(21 * scale), fill="#ffffff", width=line_w)
        
        # 将背景图层置于底层，防止高亮背景遮挡线条
        self.controls_canvas.tag_lower(self.bg_min)
        self.controls_canvas.tag_lower(self.bg_max)
        self.controls_canvas.tag_lower(self.bg_close)
        
        # 绑定事件
        self.controls_canvas.bind("<Motion>", self.on_controls_hover)
        self.controls_canvas.bind("<Leave>", self.on_controls_leave)
        self.controls_canvas.bind("<Button-1>", self.on_controls_click)
        
        # 标题栏文字不需要重复乘以 scale，Windows 本身在高 DPI 觉醒后已经处理了字体物理放大。
        # 这里指定精美、紧凑的 11 号字，并使用 fill=tk.Y 以确保在垂直高度上完美居中，绝对不会被截断，且不会遮挡右侧按钮
        self.title_label = ttk.Label(self.title_frame, text="NCTR Pro Ultra - 智能文字板块自适应修复系统", 
                                font=("Microsoft YaHei", 11, "bold"), background="#1c1c1e", foreground="#ffffff")
        self.title_label.pack(side=tk.LEFT, padx=int(15 * scale), fill=tk.Y)

        # 主工作区
        self.main_container = tk.Frame(self.root, bg="#161617")
        self.main_container.pack(fill=tk.BOTH, expand=True)

        # 左侧控制面板 (去除所有粗框，自适应 DPI 缩放宽度，确保高分屏下各功能按钮与胶囊平铺极佳、绝不截断)
        self.panel_frame = tk.Frame(self.main_container, bg="#1c1c1e", width=int(350 * scale))
        self.panel_frame.pack(fill=tk.Y, side=tk.LEFT, padx=(0, 1))
        self.panel_frame.pack_propagate(False)

        # 右侧画布区域
        self.canvas_frame = tk.Frame(self.main_container, bg="#161617")
        self.canvas_frame.pack(fill=tk.BOTH, expand=True, side=tk.RIGHT, padx=12, pady=12)

        # 画布边框处理得非常细微，贴合专业设计软件
        self.canvas = tk.Canvas(self.canvas_frame, bg="#0d0d0d", highlightthickness=0, bd=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # ------------------ 左侧侧边栏内容 ------------------
        # 1. 导入部分
        self.create_sidebar_header("1. 照片比对导入")
        
        self.btn_load_orig = ttk.Button(self.panel_frame, text="导入 原始清晰照片", command=self.load_original)
        self.btn_load_orig.pack(fill=tk.X, padx=22, pady=5)
        
        self.btn_load_opt = ttk.Button(self.panel_frame, text="导入 AI修改后照片", command=self.load_optimized)
        self.btn_load_opt.pack(fill=tk.X, padx=22, pady=5)

        # 2. 苹果风胶囊模式切换 (🎨 画笔 / 🧽 橡皮 / ⛶ 文字板块)
        self.create_sidebar_header("2. 模式与笔刷工具")
        
        self.tool_tabs_frame = tk.Frame(self.panel_frame, bg="#2c2c2e", height=36)
        self.tool_tabs_frame.pack(fill=tk.X, padx=22, pady=5)
        self.tool_tabs_frame.pack_propagate(False)
        
        # 胶囊按钮
        self.btn_tab_draw = tk.Button(self.tool_tabs_frame, text="🎨 还原笔刷", bg="#0A84FF", fg="#ffffff",
                                      bd=0, activebackground="#0A84FF", activeforeground="#ffffff",
                                      font=("Microsoft YaHei", 9, "bold"), command=lambda: self.set_tool_mode("draw"))
        self.btn_tab_draw.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        self.btn_tab_erase = tk.Button(self.tool_tabs_frame, text="🧽 擦除橡皮", bg="#2c2c2e", fg="#aeaeb2",
                                       bd=0, activebackground="#3a3a3c", activeforeground="#ffffff",
                                       font=("Microsoft YaHei", 9), command=lambda: self.set_tool_mode("erase"))
        self.btn_tab_erase.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        self.btn_tab_block = tk.Button(self.tool_tabs_frame, text="⛶ 文字板块", bg="#2c2c2e", fg="#aeaeb2",
                                       bd=0, activebackground="#3a3a3c", activeforeground="#ffffff",
                                       font=("Microsoft YaHei", 9), command=lambda: self.set_tool_mode("block"))
        self.btn_tab_block.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 滑块
        self.lbl_brush = ttk.Label(self.panel_frame, text="画笔大小: 22 px")
        self.lbl_brush.pack(anchor=tk.W, padx=22, pady=(10, 2))
        self.slider_brush = ttk.Scale(self.panel_frame, from_=3, to=120, orient=tk.HORIZONTAL, value=22, command=self.update_brush_size)
        self.slider_brush.pack(fill=tk.X, padx=22, pady=2)
        # 拖拽释放时自动清理画布中心的预览圆圈
        self.slider_brush.bind("<ButtonRelease-1>", lambda e: self.canvas.delete("brush_cursor"))

        self.lbl_feather = ttk.Label(self.panel_frame, text="边缘羽化: 8 px")
        self.lbl_feather.pack(anchor=tk.W, padx=22, pady=(8, 2))
        self.slider_feather = ttk.Scale(self.panel_frame, from_=0, to=40, orient=tk.HORIZONTAL, value=8, command=self.update_feather_size)
        self.slider_feather.pack(fill=tk.X, padx=22, pady=2)
        # 拖拽释放时才执行高负荷的大图重绘，确保拖动时帧率高达 120 FPS
        self.slider_feather.bind("<ButtonRelease-1>", lambda e: self.render_canvas())

        # 撤销与清除
        self.btn_frame = tk.Frame(self.panel_frame, bg="#1c1c1e")
        self.btn_frame.pack(fill=tk.X, padx=22, pady=(12, 5))
        
        self.btn_undo = ttk.Button(self.btn_frame, text="撤销 (Ctrl+Z)", command=self.undo)
        self.btn_undo.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        self.btn_undo.state(["disabled"])

        self.btn_clear = ttk.Button(self.btn_frame, text="重置涂抹", command=self.clear_mask)
        self.btn_clear.pack(side=tk.RIGHT, expand=True, fill=tk.X, padx=(4, 0))
        self.btn_clear.state(["disabled"])

        # 3. 对齐板块列表管理器 (Apple style Card List)
        self.create_sidebar_header("3. 文字对齐板块管理器")
        
        # 使用精致的 Frame 包裹做滚动列表
        self.list_container = tk.Frame(self.panel_frame, bg="#2c2c2e", height=160)
        self.list_container.pack(fill=tk.BOTH, expand=True, padx=22, pady=5)
        
        # 带滚动条的 canvas 承载板块卡片列表
        self.list_canvas = tk.Canvas(self.list_container, bg="#2c2c2e", highlightthickness=0, bd=0)
        self.list_scrollbar = ttk.Scrollbar(self.list_container, orient="vertical", command=self.list_canvas.yview)
        self.scrollable_frame = tk.Frame(self.list_canvas, bg="#2c2c2e")
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.list_canvas.configure(
                scrollregion=self.list_canvas.bbox("all")
            )
        )
        self.list_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.list_canvas.configure(yscrollcommand=self.list_scrollbar.set)
        
        self.list_canvas.pack(side="left", fill="both", expand=True)
        self.list_scrollbar.pack(side="right", fill="y")

        # 4. 导出
        self.create_sidebar_header("4. 导出高清修复大图")
        self.btn_save = ttk.Button(self.panel_frame, text="💾 导出最终无损图片", style="Primary.TButton", command=self.save_result)
        self.btn_save.pack(fill=tk.X, padx=22, pady=(5, 15))
        self.btn_save.state(["disabled"])

        # 底部状态条
        self.status_frame = tk.Frame(self.root, bg="#1c1c1e", height=28)
        self.status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        
        self.status_label = ttk.Label(self.status_frame, text=" 状态：请导入图像...", style="Status.TLabel")
        self.status_label.pack(side=tk.LEFT, pady=3)

        # 右下角增加图片缩放滑块区域 (一条线上面一个圆球的滑块)
        self.zoom_frame = tk.Frame(self.status_frame, bg="#1c1c1e")
        self.zoom_frame.pack(side=tk.RIGHT, padx=15, fill=tk.Y)

        lbl_minus = tk.Label(self.zoom_frame, text="－", bg="#1c1c1e", fg="#aeaeb2", font=("Microsoft YaHei", 9), cursor="hand2")
        lbl_minus.pack(side=tk.LEFT, padx=(5, 2))
        lbl_minus.bind("<Button-1>", lambda e: self.adjust_zoom_by_step(-10))

        self.zoom_slider = ttk.Scale(self.zoom_frame, from_=10, to=500, orient=tk.HORIZONTAL, value=100, command=self.on_zoom_slider_change)
        self.zoom_slider.pack(side=tk.LEFT, padx=2)
        self.zoom_slider.config(length=int(120 * scale))

        lbl_plus = tk.Label(self.zoom_frame, text="＋", bg="#1c1c1e", fg="#aeaeb2", font=("Microsoft YaHei", 9), cursor="hand2")
        lbl_plus.pack(side=tk.LEFT, padx=(2, 5))
        lbl_plus.bind("<Button-1>", lambda e: self.adjust_zoom_by_step(10))

        self.zoom_lbl = ttk.Label(self.zoom_frame, text="100%", style="Status.TLabel")
        self.zoom_lbl.pack(side=tk.LEFT, padx=5)

    def create_sidebar_header(self, text):
        lbl = ttk.Label(self.panel_frame, text=text, style="Header.TLabel", background="#1c1c1e")
        lbl.pack(anchor=tk.W, padx=16, pady=(15, 6))

    def bind_events(self):
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<Configure>", self.on_canvas_resize)
        
        # 增加 Ctrl+滚轮缩放功能
        self.canvas.bind("<Control-MouseWheel>", self.on_canvas_wheel_zoom)
        
        # 绑定右上角对比原图按钮的按住对比事件
        self.btn_compare.bind("<ButtonPress-1>", self.start_compare)
        self.btn_compare.bind("<ButtonRelease-1>", self.stop_compare)
        
        self.root.bind("<Control-z>", lambda e: self.undo())
        self.root.bind("<Control-Z>", lambda e: self.undo())
        self.root.bind("<Delete>", lambda e: self.delete_active_block())

        # 绑定窗口拖动事件 (自定义标题栏拖拽)
        self.title_frame.bind("<Button-1>", self.start_window_drag)
        self.title_frame.bind("<B1-Motion>", self.drag_window)
        self.title_label.bind("<Button-1>", self.start_window_drag)
        self.title_label.bind("<B1-Motion>", self.drag_window)
        
        # 绑定窗口边缘拖拽缩放
        self.root.bind("<Motion>", self.check_cursor_edge)
        self.root.bind("<Button-1>", self.start_window_resize, add="+")
        self.root.bind("<B1-Motion>", self.do_window_resize, add="+")
        self.root.bind("<ButtonRelease-1>", self.stop_window_resize, add="+")
        
        # 初始化拖拽缩放状态变量
        self.resize_edge = None
        self.resize_dragging = False
        self.resize_border = 8 # 8像素缩放感应边界
        
        # 绑定窗口状态恢复事件，用于无边框窗口最小化恢复
        self.root.bind("<Map>", self.on_window_restore)

    def update_status(self, text):
        self.status_label.config(text=f" 状态：{text}")

    # ----------------------------------------------------
    # 5. 胶囊按钮控制
    # ----------------------------------------------------
    def set_tool_mode(self, mode):
        self.tool_mode = mode
        
        # 重置所有标签外观
        self.btn_tab_draw.config(bg="#2c2c2e", fg="#aeaeb2", font=("Microsoft YaHei", 9))
        self.btn_tab_erase.config(bg="#2c2c2e", fg="#aeaeb2", font=("Microsoft YaHei", 9))
        self.btn_tab_block.config(bg="#2c2c2e", fg="#aeaeb2", font=("Microsoft YaHei", 9))
        
        # 高亮当前选中的胶囊
        if mode == "draw":
            self.btn_tab_draw.config(bg="#0A84FF", fg="#ffffff", font=("Microsoft YaHei", 9, "bold"))
            self.root.config(cursor="arrow")
            self.update_status("笔刷模式：涂抹以恢复原图中的文字。")
        elif mode == "erase":
            self.btn_tab_erase.config(bg="#FF453A", fg="#ffffff", font=("Microsoft YaHei", 9, "bold")) # 擦除红
            self.root.config(cursor="arrow")
            self.update_status("橡皮模式：擦除已涂抹区域，恢复为AI背景。")
        elif mode == "block":
            self.btn_tab_block.config(bg="#30D158", fg="#ffffff", font=("Microsoft YaHei", 9, "bold")) # 板块绿
            self.root.config(cursor="cross")
            self.update_status("板块模式：框选以新增对齐文字，或点击/拖拽调整已有板块。")
            
        self.render_canvas()

    # ----------------------------------------------------
    # 6. 图像加载与基础对齐
    # ----------------------------------------------------
    def load_original(self):
        path = filedialog.askopenfilename(filetypes=[("图像文件", "*.png *.jpg *.jpeg *.webp *.bmp *.tiff")])
        if not path:
            return
        self.img_orig = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if self.img_orig is None:
            messagebox.showerror("错误", "原始图像读取失败！")
            return
        self.update_status(f"载入原图: {os.path.basename(path)}")
        self.on_images_changed()

    def load_optimized(self):
        path = filedialog.askopenfilename(filetypes=[("图像文件", "*.png *.jpg *.jpeg *.webp *.bmp *.tiff")])
        if not path:
            return
        self.img_opt = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if self.img_opt is None:
            messagebox.showerror("错误", "优化照片读取失败！")
            return
        
        h, w = self.img_opt.shape[:2]
        self.mask = np.zeros((h, w), dtype=np.uint8)
        self.mask_history.clear()
        
        self.btn_undo.state(["disabled"])
        self.btn_clear.state(["!disabled"])
        self.btn_save.state(["!disabled"])
        self.update_status(f"载入优化图: {os.path.basename(path)}")
        self.on_images_changed()

    def on_images_changed(self):
        if self.img_orig is not None and self.img_opt is not None:
            self.btn_save.state(["!disabled"])
            
            # 基础对齐：直接拉伸至优化图尺寸
            h, w = self.img_opt.shape[:2]
            self.img_orig_aligned = cv2.resize(self.img_orig, (w, h), interpolation=cv2.INTER_LINEAR)
            self.blocks.clear()
            self.active_block_idx = -1
            self.update_block_list_ui()
            
            # 重新载入图片时，重置缩放系数为 100%
            self.zoom_scale = 1.0
            if hasattr(self, 'zoom_slider'):
                self.zoom_slider.set(100)
            if hasattr(self, 'zoom_lbl'):
                self.zoom_lbl.config(text="100%")
            
        self.update_display_cache()
        self.render_canvas()

    def update_display_cache(self):
        """生成极速显示缓存"""
        if self.img_opt is None:
            return

        c_w = self.canvas.winfo_width()
        c_h = self.canvas.winfo_height()
        if c_w <= 1 or c_h <= 1:
            c_w, c_h = 950, 700

        img_h, img_w = self.img_opt.shape[:2]
        self.zoom_fit_ratio = min(c_w / img_w, c_h / img_h)
        
        if not hasattr(self, 'zoom_scale'):
            self.zoom_scale = 1.0
            
        self.zoom_ratio = self.zoom_fit_ratio * self.zoom_scale
        
        self.disp_width = int(img_w * self.zoom_ratio)
        self.disp_height = int(img_h * self.zoom_ratio)
        
        self.offset_x = (c_w - self.disp_width) // 2
        self.offset_y = (c_h - self.disp_height) // 2

        self.disp_opt = cv2.resize(self.img_opt, (self.disp_width, self.disp_height), interpolation=cv2.INTER_LINEAR)
        self.disp_orig_aligned = cv2.resize(self.img_orig_aligned, (self.disp_width, self.disp_height), interpolation=cv2.INTER_LINEAR)
        self.disp_mask = cv2.resize(self.mask, (self.disp_width, self.disp_height), interpolation=cv2.INTER_NEAREST)
        self.disp_blended = self.disp_opt.copy()

    # ----------------------------------------------------
    # 7. 全局特征对齐
    # ----------------------------------------------------
    def align_global(self):
        if self.img_orig is None or self.img_opt is None:
            return
        
        self.update_status("正在全局特征匹配对齐...")
        self.root.update_idletasks()

        gray_orig = cv2.cvtColor(self.img_orig, cv2.COLOR_BGR2GRAY)
        gray_opt = cv2.cvtColor(self.img_opt, cv2.COLOR_BGR2GRAY)

        orb = cv2.ORB_create(nfeatures=5000)
        kp_orig, des_orig = orb.detectAndCompute(gray_orig, None)
        kp_opt, des_opt = orb.detectAndCompute(gray_opt, None)

        if des_orig is None or des_opt is None:
            self.fallback_global_align("未提取到特征点，退回直接拉伸。")
            return

        matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = matcher.match(des_orig, des_opt)
        matches = sorted(matches, key=lambda x: x.distance)
        good_matches = matches[:int(len(matches) * 0.25)]

        if len(good_matches) < 8:
            self.fallback_global_align("匹配点太少，退回直接拉伸。")
            return

        pts_orig = np.zeros((len(good_matches), 2), dtype=np.float32)
        pts_opt = np.zeros((len(good_matches), 2), dtype=np.float32)

        for i, m in enumerate(good_matches):
            pts_orig[i, :] = kp_orig[m.queryIdx].pt
            pts_opt[i, :] = kp_opt[m.trainIdx].pt

        try:
            h_matrix, _ = cv2.findHomography(pts_orig, pts_opt, cv2.RANSAC, 5.0)
            if h_matrix is None:
                self.fallback_global_align("计算单应性矩阵失败，退回直接拉伸。")
                return
            h, w = self.img_opt.shape[:2]
            
            # 计算全局透视对齐图
            warped = cv2.warpPerspective(self.img_orig, h_matrix, (w, h))
            # 生成作为备用的无黑边直接缩放原图
            stretched = cv2.resize(self.img_orig, (w, h), interpolation=cv2.INTER_LINEAR)
            
            # 使用二值化 Mask 自动查找 warped 透视变换后超出版布产生的纯黑色像素 (0,0,0)
            gray_warped = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
            black_mask = (gray_warped == 0)
            
            # 用拉伸的备份图将这些纯黑色空洞像素无缝补齐
            warped[black_mask] = stretched[black_mask]
            
            self.img_orig_aligned = warped
            self.update_status("全局特征对齐应用完毕（已修补越界黑边）。")
            messagebox.showinfo("对齐完成", "全局特征点自动匹配对齐成功！且边缘透视越界产生的黑边已自动无缝填补。")
        except Exception as e:
            self.fallback_global_align(f"单应矩阵计算出错: {str(e)}")

        self.recompute_all_local_blocks() # 重新叠加所有板块以防全局对齐覆盖
        self.update_display_cache()
        self.render_canvas()

    def fallback_global_align(self, reason):
        h, w = self.img_opt.shape[:2]
        self.img_orig_aligned = cv2.resize(self.img_orig, (w, h), interpolation=cv2.INTER_LINEAR)
        self.update_status(f"对齐回退：{reason}")

    # ----------------------------------------------------
    # 8. 板块大小编辑及对齐引擎 (自适应分辨率重构)
    # ----------------------------------------------------
    def recompute_all_local_blocks(self):
        """对所有存量板块重新进行拼合覆盖运算"""
        if self.img_orig is None or self.img_opt is None:
            return
        
        # 1. 恢复底图
        h, w = self.img_opt.shape[:2]
        self.img_orig_aligned = cv2.resize(self.img_orig, (w, h), interpolation=cv2.INTER_LINEAR)
        
        # 2. 依次计算并贴上每个板块
        for idx, block in enumerate(self.blocks):
            self.compute_single_block_alignment(idx)

    def color_transfer(self, source, target):
        """
        Reinhard色彩传递算法：将source图像的色彩风格/亮度分布迁移至target图像的分布。
        这里source是原图局部(aligned_patch)，target是AI优化后的文字局部(patch_opt)。
        """
        try:
            # 转换到 LAB 色彩空间
            src_lab = cv2.cvtColor(source, cv2.COLOR_BGR2LAB).astype(np.float32)
            tgt_lab = cv2.cvtColor(target, cv2.COLOR_BGR2LAB).astype(np.float32)
            
            # 分离通道
            s_l, s_a, s_b = cv2.split(src_lab)
            t_l, t_a, t_b = cv2.split(tgt_lab)
            
            # 计算源图像的均值和标准差
            s_l_mean, s_l_std = cv2.meanStdDev(s_l)
            s_a_mean, s_a_std = cv2.meanStdDev(s_a)
            s_b_mean, s_b_std = cv2.meanStdDev(s_b)
            
            # 计算目标图像的均值和标准差
            t_l_mean, t_l_std = cv2.meanStdDev(t_l)
            t_a_mean, t_a_std = cv2.meanStdDev(t_a)
            t_b_mean, t_b_std = cv2.meanStdDev(t_b)
            
            # 提取标量数值，防止 OpenCV 返回矩阵
            s_l_mean, s_l_std = s_l_mean[0][0], s_l_std[0][0]
            s_a_mean, s_a_std = s_a_mean[0][0], s_a_std[0][0]
            s_b_mean, s_b_std = s_b_mean[0][0], s_b_std[0][0]
            
            t_l_mean, t_l_std = t_l_mean[0][0], t_l_std[0][0]
            t_a_mean, t_a_std = t_a_mean[0][0], t_a_std[0][0]
            t_b_mean, t_b_std = t_b_mean[0][0], t_b_std[0][0]
            
            # 防零除保护
            eps = 1e-5
            s_l_std = max(s_l_std, eps)
            s_a_std = max(s_a_std, eps)
            s_b_std = max(s_b_std, eps)
            
            # 色彩迁移公式：dst = (src - src_mean) * (tgt_std / src_std) + tgt_mean
            n_l = (s_l - s_l_mean) * (t_l_std / s_l_std) + t_l_mean
            n_a = (s_a - s_a_mean) * (t_a_std / s_a_std) + t_a_mean
            n_b = (s_b - s_b_mean) * (t_b_std / s_b_std) + t_b_mean
            
            # 限制在 LAB 取值范围
            n_l = np.clip(n_l, 0, 255)
            n_a = np.clip(n_a, 42, 226)
            n_b = np.clip(n_b, 20, 223)
            
            # 合并通道并转换回 BGR
            transfered = cv2.merge([n_l, n_a, n_b]).astype(np.uint8)
            result = cv2.cvtColor(transfered, cv2.COLOR_LAB2BGR)
            return result
        except Exception as e:
            print("[COLOR_TRANSFER] Failed, returning source:", e)
            return source

    def compute_single_block_alignment(self, idx):
        """执行指定板块的高保真自适应尺寸模板对齐，并以整张底片投影/平移对齐的方式拼合到底图中，防止边缘截断与变形"""
        if idx < 0 or idx >= len(self.blocks):
            return
        
        block = self.blocks[idx]
        x, y, w, h = block["rect"]
        
        # 严格限位拦截，防止切片越界导致 empty 异常崩溃
        img_h_limit, img_w_limit = self.img_opt.shape[:2]
        x = max(0, min(x, img_w_limit - 2))
        y = max(0, min(y, img_h_limit - 2))
        w = max(4, min(w, img_w_limit - x))
        h = max(4, min(h, img_h_limit - y))
        block["rect"] = [x, y, w, h]
        
        # 像素投射比例
        scale_x = self.img_orig.shape[1] / self.img_opt.shape[1]
        scale_y = self.img_orig.shape[0] / self.img_opt.shape[0]

        x_orig = int(x * scale_x)
        y_orig = int(y * scale_y)
        w_orig = int(w * scale_x)
        h_orig = int(h * scale_y)

        # 板块切片
        patch_opt = self.img_opt[y:y+h, x:x+w]
        patch_opt_gray = cv2.cvtColor(patch_opt, cv2.COLOR_BGR2GRAY)

        # 原图定位的搜索区域 (扩大 pad)
        pad_x = int(70 * scale_x)
        pad_y = int(70 * scale_y)
        orig_h, orig_w = self.img_orig.shape[:2]

        sx = max(0, x_orig - pad_x)
        sy = max(0, y_orig - pad_y)
        ex = min(orig_w, x_orig + w_orig + pad_x)
        ey = min(orig_h, y_orig + h_orig + pad_y)

        search_orig = self.img_orig[sy:ey, sx:ex]
        
        # 重采样原图局部搜索区至优化图同尺度空间
        target_search_w = int(search_orig.shape[1] / scale_x)
        target_search_h = int(search_orig.shape[0] / scale_y)
        
        # 优化图尺度下的搜索区域起点
        sx_opt = sx / scale_x
        sy_opt = sy / scale_y

        h_opt, w_opt = self.img_opt.shape[:2]
        # 准备整张等比缩放的底片
        stretched = cv2.resize(self.img_orig, (w_opt, h_opt), interpolation=cv2.INTER_LINEAR)

        match_success = False
        aligned_patch = None

        if search_orig.size > 0:
            search_orig_rescaled = cv2.resize(search_orig, (target_search_w, target_search_h), interpolation=cv2.INTER_LINEAR)
            search_orig_rescaled_gray = cv2.cvtColor(search_orig_rescaled, cv2.COLOR_BGR2GRAY)

            # 1. 优先采用模板匹配计算刚性平移并进行变形拉伸匹配
            if target_search_w >= w and target_search_h >= h:
                try:
                    res = cv2.matchTemplate(search_orig_rescaled_gray, patch_opt_gray, cv2.TM_CCOEFF_NORMED)
                    _, max_val, _, max_loc = cv2.minMaxLoc(res)
                    
                    if max_val > 0.38:
                        best_x_opt = max_loc[0]
                        best_y_opt = max_loc[1]
                        
                        # 匹配成功点在优化图尺度下的坐标
                        match_x_opt = sx_opt + best_x_opt
                        match_y_opt = sy_opt + best_y_opt
                        
                        # 定义 3 对控制点以支持非刚性拉伸变形，强制原图拉伸以匹配 AI 框的长宽比
                        pts_src = np.float32([
                            [match_x_opt, match_y_opt],
                            [match_x_opt + w, match_y_opt],
                            [match_x_opt, match_y_opt + h]
                        ])
                        pts_dst = np.float32([
                            [x, y],
                            [x + w, y],
                            [x, y + h]
                        ])
                        
                        # 计算仿射变换矩阵（支持变形拉伸）
                        M_global = cv2.getAffineTransform(pts_src, pts_dst)
                        
                        # 作用于整张底片的大图仿射变换
                        stretched_shifted = cv2.warpAffine(stretched, M_global, (w_opt, h_opt), borderMode=cv2.BORDER_REPLICATE)
                        aligned_patch = stretched_shifted[y:y+h, x:x+w]
                        match_success = True
                        print(f"[ALIGN] Template matched. max_val={max_val:.3f}, match_x_opt={match_x_opt:.2f}, match_y_opt={match_y_opt:.2f}")
                except Exception as e:
                    print("Block template matching failed:", e)

            # 2. 如果模板匹配未达阈值，进入高精透视特征点匹配（ORB）
            if not match_success:
                try:
                    orb = cv2.ORB_create(nfeatures=1000)
                    kp1, des1 = orb.detectAndCompute(search_orig_rescaled_gray, None)
                    kp2, des2 = orb.detectAndCompute(patch_opt_gray, None)
                    
                    if des1 is not None and des2 is not None:
                        matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
                        matches = matcher.match(des1, des2)
                        if len(matches) >= 4:
                            pts1 = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
                            pts2 = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
                            
                            # 计算局部单应性透视变换矩阵 h_mat
                            h_mat, _ = cv2.findHomography(pts1, pts2, cv2.RANSAC, 3.0)
                            
                            if h_mat is not None:
                                # 完美的线性代数推导：将局部单应性矩阵升级为全局对齐透视矩阵
                                T_dst = np.array([[1, 0, x], [0, 1, y], [0, 0, 1]], dtype=np.float32)
                                T_src = np.array([[1, 0, -sx_opt], [0, 1, -sy_opt], [0, 0, 1]], dtype=np.float32)
                                H_global = T_dst @ h_mat @ T_src
                                
                                # 全局透视投影变换整张底片，防止黑边和文字扭曲不对齐
                                stretched_shifted = cv2.warpPerspective(stretched, H_global, (w_opt, h_opt), borderMode=cv2.BORDER_REPLICATE)
                                aligned_patch = stretched_shifted[y:y+h, x:x+w]
                                match_success = True
                                print(f"[ALIGN] ORB matched. matches_count={len(matches)}")
                except Exception as e:
                    print("Block feature matching failed:", e)

        # 3. 兜底保护：如果全部失败，直接取物理位置对应的底片区域贴回
        if not match_success or aligned_patch is None:
            aligned_patch = stretched[y:y+h, x:x+w]
            print("[ALIGN] Fallback to physical position alignment.")

        # 自动色彩传递：将源底图局部的色彩和亮度风格迁移匹配至AI图，消除缝隙色差
        aligned_patch = self.color_transfer(aligned_patch, patch_opt)

        # 覆写大图对齐掩膜对应区域
        self.img_orig_aligned[y:y+h, x:x+w] = aligned_patch
        
        # 记录对齐状态并输出详细状态指示
        block["align_status"] = "success" if match_success else "failed"
        if match_success:
            self.update_status(f"【对齐成功】板块 '{block['label']}' 已配准，色彩和亮度已自动适应AI图！")
        else:
            self.update_status(f"【对齐失败】板块 '{block['label']}' 未找到特征。请拖动边框手动微调！")
        
        print(f"[ALIGN_BLOCK] idx={idx}, label={block['label']} | rect: x={x}, y={y}, w={w}, h={h}")
        print(f"  -> match_success={match_success}")

    # ----------------------------------------------------
    # 9. 板块交互、控制点手柄判定及移动编辑
    # ----------------------------------------------------
    def get_handle_under_mouse(self, mx, my):
        """侦测鼠标是否击中了某个板块的控制手柄或其中心内部"""
        for idx, block in enumerate(self.blocks):
            x, y, w, h = block["rect"]
            cx1 = int(x * self.zoom_ratio) + self.offset_x
            cy1 = int(y * self.zoom_ratio) + self.offset_y
            cx2 = int((x + w) * self.zoom_ratio) + self.offset_x
            cy2 = int((y + h) * self.zoom_ratio) + self.offset_y
            
            # 8个控制点手柄中心坐标
            handles = {
                "nw": (cx1, cy1),
                "n": ((cx1+cx2)//2, cy1),
                "ne": (cx2, cy1),
                "e": (cx2, (cy1+cy2)//2),
                "se": (cx2, cy2),
                "s": ((cx1+cx2)//2, cy2),
                "sw": (cx1, cy2),
                "w": (cx1, (cy1+cy2)//2)
            }
            
            # 手柄热力判定区 (8像素)
            for key, pos in handles.items():
                hx, hy = pos
                if abs(mx - hx) <= 8 and abs(my - hy) <= 8:
                    return idx, key
            
            # 内部判定 (用以移动板块)
            if cx1 <= mx <= cx2 and cy1 <= my <= cy2:
                return idx, "move"
                
        return -1, None

    def update_block_coords_by_drag(self, idx, handle, event_x, event_y):
        """根据拖拽手柄实时变换板块的位置和比例，基于大图物理坐标运算防止截断误差"""
        if idx < 0 or idx >= len(self.blocks):
            return
        
        block = self.blocks[idx]
        
        # 将当前鼠标转换为大图坐标
        cur_img_x, cur_img_y = self.canvas_to_img_coords(event_x, event_y)
        
        # 计算大图坐标系下的偏移量
        dx_img = cur_img_x - self.drag_start_img_x
        dy_img = cur_img_y - self.drag_start_img_y
        
        # 初始大图矩形坐标
        sx, sy, sw, sh = self.drag_start_rect
        
        if handle == "move":
            # 整体平移，完全不改变宽高，绝对精确
            new_x = sx + dx_img
            new_y = sy + dy_img
            
            # 限制在大图范围内
            img_w, img_h = self.img_opt.shape[1], self.img_opt.shape[0]
            new_x = max(0, min(new_x, img_w - sw))
            new_y = max(0, min(new_y, img_h - sh))
            
            block["rect"] = [new_x, new_y, sw, sh]
        else:
            # 边界拉伸，最小尺寸 10 像素
            ex = sx + sw
            ey = sy + sh
            
            if "w" in handle:
                sx = min(sx + dx_img, ex - 10)
                sw = ex - sx
            if "e" in handle:
                ex = max(ex + dx_img, sx + 10)
                sw = ex - sx
            if "n" in handle:
                sy = min(sy + dy_img, ey - 10)
                sh = ey - sy
            if "s" in handle:
                ey = max(ey + dy_img, sy + 10)
                sh = ey - sy
                
            block["rect"] = [sx, sy, sw, sh]

    def select_block(self, idx):
        self.active_block_idx = idx
        self.update_block_list_ui()
        self.render_canvas()

    def delete_active_block(self):
        """按 Delete 键或点击按钮删除选中的板块"""
        if self.active_block_idx != -1:
            self.delete_block_by_idx(self.active_block_idx)

    def delete_block_by_idx(self, idx):
        """按索引彻底移去某个板块"""
        if 0 <= idx < len(self.blocks):
            removed_label = self.blocks[idx]["label"]
            self.blocks.pop(idx)
            
            # 若删除的是激活板块，则重置选中项
            if self.active_block_idx == idx:
                self.active_block_idx = -1
            elif self.active_block_idx > idx:
                self.active_block_idx -= 1
                
            # 重新标序号
            for i, b in enumerate(self.blocks):
                b["label"] = f"板块 {i+1}"
                
            self.update_status(f"已删除：{removed_label}")
            self.update_block_list_ui()
            
            self.recompute_all_local_blocks()
            self.update_display_cache()
            self.render_canvas()

    def update_block_list_ui(self):
        """重建左侧列表的板块管理器卡片 (苹果风扁平精致卡片样式)"""
        # 清空滚动框架下的所有组件
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
            
        if not self.blocks:
            lbl = ttk.Label(self.scrollable_frame, text="无活跃板块。请在板块模式下\n用鼠标在画布中拉框创建。", 
                            background="#2c2c2e", font=("Microsoft YaHei", 9))
            lbl.pack(pady=20, padx=15)
            return

        for idx, block in enumerate(self.blocks):
            rect = block["rect"]
            is_active = (idx == self.active_block_idx)
            
            # 苹果风格卡片背景色设计 (选中卡片背景发蓝，普通卡片微黑)
            card_bg = "#3a3a3c" if is_active else "#1c1c1e"
            card_border = "#0A84FF" if is_active else "#2c2c2e"
            
            card = tk.Frame(self.scrollable_frame, bg=card_bg, bd=1, highlightbackground=card_border, highlightthickness=1)
            card.pack(fill=tk.X, padx=10, pady=4)
            
            # 卡片绑定点击选择事件
            def make_select_callback(i=idx):
                return lambda e: self.select_block(i)
            
            card.bind("<Button-1>", make_select_callback())
            
            # 板块标签名
            lbl_title = tk.Label(card, text=block["label"], bg=card_bg, fg="#ffffff", font=("Microsoft YaHei", 9, "bold"))
            lbl_title.pack(side=tk.LEFT, padx=10, pady=5)
            lbl_title.bind("<Button-1>", make_select_callback())
            
            # 坐标显示
            lbl_coords = tk.Label(card, text=f"尺寸: {rect[2]}x{rect[3]}", bg=card_bg, fg="#8e8e93", font=("Segoe UI", 8))
            lbl_coords.pack(side=tk.LEFT, padx=5)
            lbl_coords.bind("<Button-1>", make_select_callback())
            
            # 一键删除按钮
            def make_delete_callback(i=idx):
                return lambda: self.delete_block_by_idx(i)
                
            btn_del = tk.Button(card, text="✕", bg=card_bg, fg="#ff453a", bd=0, activebackground=card_bg, 
                                activeforeground="#ff3333", font=("Segoe UI", 9, "bold"), command=make_delete_callback())
            btn_del.pack(side=tk.RIGHT, padx=8)

    # ----------------------------------------------------
    # 10. 极致涂抹性能与事件处理
    # ----------------------------------------------------
    def change_mode(self):
        # 兼容 ttk 滑动控制
        pass

    def update_brush_size(self, val):
        self.brush_size = int(float(val))
        self.lbl_brush.config(text=f"画笔大小: {self.brush_size} px")
        
        # 极速在 Canvas 视口中心建立大小预览指示圈，不发生背景大图重叠绘制，丝滑顺畅
        if self.img_opt is not None:
            self.canvas.delete("brush_cursor")
            cw = self.canvas.winfo_width()
            ch = self.canvas.winfo_height()
            cx, cy = cw // 2, ch // 2
            r = self.brush_size * self.zoom_ratio / 2.0
            color = "#00ff66" if self.tool_mode == "draw" else "#ff3333"
            self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=2, tags="brush_cursor")

    def update_feather_size(self, val):
        self.feather_size = int(float(val))
        self.lbl_feather.config(text=f"边缘羽化: {self.feather_size} px")

    def clear_mask(self):
        if self.mask is not None:
            self.save_to_history()
            self.mask.fill(0)
            if self.disp_mask is not None:
                self.disp_mask.fill(0)
            self.update_status("涂抹已清空。")
            self.render_canvas()

    def save_to_history(self):
        if self.mask is not None:
            self.mask_history.append(self.mask.copy())
            if len(self.mask_history) > self.max_history:
                self.mask_history.pop(0)
            self.btn_undo.state(["!disabled"])

    def undo(self):
        if self.mask_history:
            self.mask = self.mask_history.pop()
            if not self.mask_history:
                self.btn_undo.state(["disabled"])
            self.update_display_cache()
            self.render_canvas()
            self.update_status("撤销完成。")

    def on_mouse_down(self, event):
        if self.img_opt is None:
            return
        
        if self.tool_mode == "block":
            # 1. 尝试检测手柄
            idx, handle = self.get_handle_under_mouse(event.x, event.y)
            if idx != -1:
                self.active_block_idx = idx
                self.resizing_handle = handle
                # 记录物理大图尺度的拖拽起点，防止截断抖动
                self.drag_start_img_x, self.drag_start_img_y = self.canvas_to_img_coords(event.x, event.y)
                self.drag_start_rect = list(self.blocks[idx]["rect"])
                self.drag_start_x = event.x
                self.drag_start_y = event.y
                self.update_block_list_ui()
                self.render_canvas()
            else:
                # 2. 如果点击空白处，进行新板块拉框创建
                self.active_block_idx = -1
                self.resizing_handle = None
                self.drag_start_x = event.x
                self.drag_start_y = event.y
                if self.drag_rect_id:
                    self.canvas.delete(self.drag_rect_id)
                self.drag_rect_id = self.canvas.create_rectangle(event.x, event.y, event.x, event.y, 
                                                                 outline="#30D158", width=2, dash=(4, 4))
                self.update_block_list_ui()
                self.render_canvas()
        else:
            self.save_to_history()
            self.last_paint_x = event.x
            self.last_paint_y = event.y
            self.paint_on_disp_mask(event.x, event.y, is_start=True)

    def on_mouse_drag(self, event):
        if self.img_opt is None:
            return

        if self.tool_mode == "block":
            if self.resizing_handle is not None:
                # 动态更新当前拉伸板块的大小/位置 (在拖动中仅绘制，避免重绘大图以确保 120 FPS)
                self.update_block_coords_by_drag(self.active_block_idx, self.resizing_handle, event.x, event.y)
                self.render_canvas_fast_block_outline()
            else:
                # 拖拽出新选框
                if self.drag_rect_id:
                    self.canvas.coords(self.drag_rect_id, self.drag_start_x, self.drag_start_y, event.x, event.y)
        else:
            # 笔刷模式节流
            dx = event.x - self.last_paint_x
            dy = event.y - self.last_paint_y
            if dx*dx + dy*dy < self.throttle_threshold_sq:
                return

            self.paint_on_disp_mask(event.x, event.y, is_start=False)
            self.last_paint_x = event.x
            self.last_paint_y = event.y
            self.draw_brush_cursor(event)

    def paint_on_disp_mask(self, cur_x, cur_y, is_start=False):
        if self.disp_mask is None or self.mask is None:
            return
            
        r_disp = max(1, int(self.brush_size * self.zoom_ratio))
        cx2 = cur_x - self.offset_x
        cy2 = cur_y - self.offset_y
        
        if is_start:
            cx1, cy1 = cx2, cy2
        else:
            cx1 = self.last_paint_x - self.offset_x
            cy1 = self.last_paint_y - self.offset_y
            
        val = 255 if self.tool_mode == "draw" else 0
        
        # 1. 更新低清掩膜缓存，维持实时的低延迟局部更新
        cv2.line(self.disp_mask, (int(cx1), int(cy1)), (int(cx2), int(cy2)), val, thickness=r_disp)
        
        # 2. 同步计算并绘制大图高清掩膜 Mask，消除缩放插值引起的笔刷偏移与缩水走样
        ox2, oy2 = self.canvas_to_img_coords(cur_x, cur_y)
        if is_start:
            ox1, oy1 = ox2, oy2
        else:
            ox1, oy1 = self.canvas_to_img_coords(self.last_paint_x, self.last_paint_y)
            
        cv2.line(self.mask, (int(ox1), int(oy1)), (int(ox2), int(oy2)), val, thickness=self.brush_size)
        
        # 3. 极速进行笔刷覆盖区域的局域 patch 高斯混合
        self.render_local_blended_patch(cx1, cy1, cx2, cy2, r_disp)

    def render_local_blended_patch(self, cx1, cy1, cx2, cy2, r_disp):
        if self.disp_opt is None or self.disp_orig_aligned is None or self.disp_mask is None:
            return

        f_size = max(0, int(self.feather_size * self.zoom_ratio))
        
        # 划分局部 patch
        x_min = int(min(cx1, cx2) - r_disp - f_size * 2 - 5)
        x_max = int(max(cx1, cx2) + r_disp + f_size * 2 + 5)
        y_min = int(min(cy1, cy2) - r_disp - f_size * 2 - 5)
        y_max = int(max(cy1, cy2) + r_disp + f_size * 2 + 5)

        x_min = max(0, x_min)
        y_min = max(0, y_min)
        x_max = min(self.disp_width, x_max)
        y_max = min(self.disp_height, y_max)

        if x_max <= x_min or y_max <= y_min:
            return

        disp_opt_patch = self.disp_opt[y_min:y_max, x_min:x_max]
        disp_orig_patch = self.disp_orig_aligned[y_min:y_max, x_min:x_max]
        disp_mask_patch = self.disp_mask[y_min:y_max, x_min:x_max]

        if f_size > 0:
            ksize = f_size * 2 + 1
            mask_blurred = cv2.GaussianBlur(disp_mask_patch, (ksize, ksize), 0)
        else:
            mask_blurred = disp_mask_patch

        alpha = mask_blurred.astype(np.float32) / 255.0
        alpha = np.expand_dims(alpha, axis=2)

        # 转换至物理线性空间进行 Alpha 融合 (Gamma = 2.2)，对齐 Web 端的 GPU 渲染质感，消除灰暗过渡边缘
        disp_orig_linear = np.power(disp_orig_patch.astype(np.float32) / 255.0, 2.2)
        disp_opt_linear = np.power(disp_opt_patch.astype(np.float32) / 255.0, 2.2)
        blended_linear = disp_orig_linear * alpha + disp_opt_linear * (1.0 - alpha)
        
        # 还原回非线性 sRGB 空间
        blended_patch = np.power(blended_linear, 1.0 / 2.2) * 255.0
        blended_patch = np.clip(blended_patch, 0, 255).astype(np.uint8)

        # 写回全图低清缓存
        self.disp_blended[y_min:y_max, x_min:x_max] = blended_patch

        blended_rgb = cv2.cvtColor(self.disp_blended, cv2.COLOR_BGR2RGB)
        self.pil_img_fast = Image.fromarray(blended_rgb)
        self.tk_img = ImageTk.PhotoImage(self.pil_img_fast)
        
        # 硬件级的 canvas 更新
        if self.image_on_canvas is not None:
            self.canvas.itemconfig(self.image_on_canvas, image=self.tk_img)
            self.canvas.coords(self.image_on_canvas, self.offset_x, self.offset_y)
        else:
            self.image_on_canvas = self.canvas.create_image(self.offset_x, self.offset_y, 
                                                            anchor=tk.NW, image=self.tk_img)
            self.canvas.tag_lower(self.image_on_canvas)

    def on_mouse_up(self, event):
        if self.img_opt is None:
            return

        if self.tool_mode == "block":
            if self.resizing_handle is not None:
                # 拖拽调整已有板块结束：重新计算所有板块的自适应对齐，防止残留
                self.update_status(f"更新{self.blocks[self.active_block_idx]['label']}的对齐微调中...")
                self.recompute_all_local_blocks()
                
                self.resizing_handle = None
                self.update_block_list_ui()
                self.update_display_cache()
                self.render_canvas()
            else:
                # 框选拉框创建新板块结束
                if self.drag_rect_id:
                    self.canvas.delete(self.drag_rect_id)
                    self.drag_rect_id = None
                
                # 新增板块
                ox1, oy1 = self.canvas_to_img_coords(self.drag_start_x, self.drag_start_y)
                ox2, oy2 = self.canvas_to_img_coords(event.x, event.y)
                
                bx = min(ox1, ox2)
                by = min(oy1, oy2)
                bw = abs(ox1 - ox2)
                bh = abs(oy1 - oy2)
                
                if bw > 8 and bh > 8:
                    new_idx = len(self.blocks)
                    self.blocks.append({"rect": [bx, by, bw, bh], "label": f"板块 {new_idx+1}"})
                    self.active_block_idx = new_idx
                    
                    self.compute_single_block_alignment(new_idx)
                    self.update_block_list_ui()
                    self.update_display_cache()
                    self.render_canvas()
                else:
                    self.update_status("选框过小，未创建板块。")
        else:
            # 涂抹结束，由于绘制时已实时同步更新了高清 Mask，在此处直接重绘刷新即可，完美杜绝因插值带来的任何偏移！
            self.render_canvas()
            self.draw_brush_cursor(event)

    def on_mouse_move(self, event):
        """鼠标移动悬停侦测以调整光标形态和绘制"""
        if self.tool_mode == "block":
            self.canvas.delete("brush_cursor")
            # 判定悬停在哪个手柄上以改变光标图标
            idx, handle = self.get_handle_under_mouse(event.x, event.y)
            if idx != -1:
                if handle == "move":
                    self.canvas.config(cursor="fleur")
                elif handle in ["nw", "se"]:
                    self.canvas.config(cursor="size_nw_se")
                elif handle in ["ne", "sw"]:
                    self.canvas.config(cursor="size_ne_sw")
                elif handle in ["n", "s"]:
                    self.canvas.config(cursor="size_ns")
                elif handle in ["e", "w"]:
                    self.canvas.config(cursor="size_we")
            else:
                self.canvas.config(cursor="cross")
        else:
            self.canvas.config(cursor="arrow")
            self.draw_brush_cursor(event)

    def draw_brush_cursor(self, event):
        if self.img_opt is None:
            return
        self.canvas.delete("brush_cursor")
        x, y = event.x, event.y
        r = self.brush_size * self.zoom_ratio / 2.0
        color = "#00ff66" if self.tool_mode == "draw" else "#ff3333"
        self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=color, width=1, tags="brush_cursor")

    # ----------------------------------------------------
    # 11. 渲染模块 (精美苹果风高亮虚线框与 8 点手柄)
    # ----------------------------------------------------
    def render_canvas_fast_block_outline(self):
        """【极速板块指示线更新】在拖拽和 Resize 选区时调用，使框选指示框拖动流畅无比"""
        self.canvas.delete("block_outline")
        for idx, block in enumerate(self.blocks):
            x, y, w, h = block["rect"]
            cx1 = int(x * self.zoom_ratio) + self.offset_x
            cy1 = int(y * self.zoom_ratio) + self.offset_y
            cx2 = int((x + w) * self.zoom_ratio) + self.offset_x
            cy2 = int((y + h) * self.zoom_ratio) + self.offset_y
            
            is_active = (idx == self.active_block_idx)
            
            # 动态获取并呈现对齐提示状态，红/绿直观指示
            status = block.get("align_status", "pending")
            if status == "success":
                # 对齐成功：系统亮绿 / 绿
                outline_color = "#30D158" if is_active else "#248A3D"
                status_text = " [对齐成功]"
                handle_fill = "#30D158"
            elif status == "failed":
                # 对齐失败：醒目红 / 暗红
                outline_color = "#FF453A" if is_active else "#B22222"
                status_text = " [对齐失败/请手动微调]"
                handle_fill = "#FF453A"
            else:
                # 待计算：浅蓝 / 暗灰
                outline_color = "#0A84FF" if is_active else "#8e8e93"
                status_text = ""
                handle_fill = "#0A84FF"
                
            dash_style = None if is_active else (2, 2)
            
            # 画主矩形指示线
            self.canvas.create_rectangle(cx1, cy1, cx2, cy2, outline=outline_color, 
                                         width=2 if is_active else 1.2, dash=dash_style, tags="block_outline")
            
            # 绘制板块文字名标签（含对齐提示状态）
            display_label = block["label"] + status_text
            self.canvas.create_text(cx1 + 8, cy1 + 14, text=display_label, fill=outline_color, 
                                     anchor=tk.W, font=("Microsoft YaHei", 9, "bold"), tags="block_outline")

            # 如果是被选中的板块，绘制苹果标准的 8 个高亮控制调整小手柄
            if is_active:
                handles = [
                    (cx1, cy1),                  # nw
                    ((cx1+cx2)//2, cy1),         # n
                    (cx2, cy1),                  # ne
                    (cx2, (cy1+cy2)//2),         # e
                    (cx2, cy2),                  # se
                    ((cx1+cx2)//2, cy2),         # s
                    (cx1, cy2),                  # sw
                    (cx1, (cy1+cy2)//2)          # w
                ]
                for hx, hy in handles:
                    # 绘制白色描边、根据状态色填充的苹果风实心圆手柄小点
                    self.canvas.create_oval(hx - 5, hy - 5, hx + 5, hy + 5, 
                                            fill=handle_fill, outline="#ffffff", width=1.5, tags="block_outline")

    def render_canvas(self):
        """静态渲染大图，松开鼠标及图片初始化时调用"""
        if self.img_opt is None:
            self.canvas.delete("all")
            self.image_on_canvas = None
            return

        # 对比原图状态：只显示未做任何融合的对齐原图，且不绘制板块选框
        if hasattr(self, 'show_compare_orig') and self.show_compare_orig:
            disp_rgb = cv2.cvtColor(self.disp_orig_aligned, cv2.COLOR_BGR2RGB)
            self.tk_img = ImageTk.PhotoImage(Image.fromarray(disp_rgb))
            if self.image_on_canvas is not None:
                self.canvas.itemconfig(self.image_on_canvas, image=self.tk_img)
                self.canvas.coords(self.image_on_canvas, self.offset_x, self.offset_y)
            else:
                self.image_on_canvas = self.canvas.create_image(self.offset_x, self.offset_y, 
                                                                anchor=tk.NW, image=self.tk_img)
                self.canvas.tag_lower(self.image_on_canvas)
            self.canvas.delete("block_outline")
            return

        # 性能优化：检查mask是否有涂抹内容，无涂抹时跳过昂贵的混合计算
        has_mask = self.mask is not None and np.any(self.mask > 0)

        if has_mask:
            # 1. 在大图分辨率做高精融合
            if self.feather_size > 0:
                ksize = self.feather_size * 2 + 1
                mask_blurred = cv2.GaussianBlur(self.mask, (ksize, ksize), 0)
            else:
                mask_blurred = self.mask

            alpha = mask_blurred.astype(np.float32) / 255.0
            alpha = np.expand_dims(alpha, axis=2)

            # 转换至物理线性空间进行 Alpha 融合 (Gamma = 2.2)，对齐 Web 端的 GPU 渲染质感，消除灰暗过渡边缘
            orig_linear = np.power(self.img_orig_aligned.astype(np.float32) / 255.0, 2.2)
            opt_linear = np.power(self.img_opt.astype(np.float32) / 255.0, 2.2)
            blended_linear = orig_linear * alpha + opt_linear * (1.0 - alpha)
            
            # 还原回非线性 sRGB 空间
            blended = np.power(blended_linear, 1.0 / 2.2) * 255.0
            blended = np.clip(blended, 0, 255).astype(np.uint8)
        else:
            blended = self.img_opt

        # 缓存全图融合结果，缩放预览时直接用缓存做resize
        self._cached_blended_full = blended

        # 同步更新低清显示混合缓存
        self.disp_blended = cv2.resize(blended, (self.disp_width, self.disp_height), interpolation=cv2.INTER_LINEAR)

        # 2. 极速生成渲染图
        blended_rgb = cv2.cvtColor(self.disp_blended, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(blended_rgb)
        self.tk_img = ImageTk.PhotoImage(pil_img)

        # 3. Canvas 图像复用重绘
        if self.image_on_canvas is not None:
            self.canvas.itemconfig(self.image_on_canvas, image=self.tk_img)
            self.canvas.coords(self.image_on_canvas, self.offset_x, self.offset_y)
        else:
            self.image_on_canvas = self.canvas.create_image(self.offset_x, self.offset_y, 
                                                            anchor=tk.NW, image=self.tk_img)
            self.canvas.tag_lower(self.image_on_canvas)
        
        # 4. 重新绘制板块指示线与调整点
        self.render_canvas_fast_block_outline()

    def canvas_to_img_coords(self, cx, cy):
        if self.img_opt is None:
            return 0, 0
        img_w, img_h = self.img_opt.shape[1], self.img_opt.shape[0]
        
        img_x = (cx - self.offset_x) / self.zoom_ratio
        img_y = (cy - self.offset_y) / self.zoom_ratio
        
        img_x = int(np.clip(img_x, 0, img_w - 1))
        img_y = int(np.clip(img_y, 0, img_h - 1))
        
        return img_x, img_y

    def on_canvas_resize(self, event):
        # 性能优化：窗口resize防抖，停止拖动150ms后才做全量重算
        if self._resize_debounce_id is not None:
            self.root.after_cancel(self._resize_debounce_id)
        self._resize_debounce_id = self.root.after(150, self._do_resize_render)



    # ----------------------------------------------------
    # 11.5 图片缩放与对比原图交互控制
    # ----------------------------------------------------
    def _do_resize_render(self):
        """防抖回调：窗口resize停止后执行全量重算"""
        self._resize_debounce_id = None
        self.update_display_cache()
        self.render_canvas()

    def _render_canvas_fast_zoom(self):
        """极速缩放预览：跳过大图高斯模糊混合，直接用缓存的融合结果做resize"""
        if self.img_opt is None:
            return

        c_w = self.canvas.winfo_width()
        c_h = self.canvas.winfo_height()
        if c_w <= 1 or c_h <= 1:
            c_w, c_h = 950, 700

        img_h, img_w = self.img_opt.shape[:2]
        self.zoom_fit_ratio = min(c_w / img_w, c_h / img_h)
        self.zoom_ratio = self.zoom_fit_ratio * self.zoom_scale

        self.disp_width = int(img_w * self.zoom_ratio)
        self.disp_height = int(img_h * self.zoom_ratio)
        self.offset_x = (c_w - self.disp_width) // 2
        self.offset_y = (c_h - self.disp_height) // 2

        # 用缓存的全图融合结果快速resize，跳过大图GaussianBlur（最耗时的步骤）
        source = self._cached_blended_full if self._cached_blended_full is not None else self.img_opt
        fast_disp = cv2.resize(source, (self.disp_width, self.disp_height), interpolation=cv2.INTER_LINEAR)

        fast_rgb = cv2.cvtColor(fast_disp, cv2.COLOR_BGR2RGB)
        self.tk_img = ImageTk.PhotoImage(Image.fromarray(fast_rgb))

        if self.image_on_canvas is not None:
            self.canvas.itemconfig(self.image_on_canvas, image=self.tk_img)
            self.canvas.coords(self.image_on_canvas, self.offset_x, self.offset_y)
        else:
            self.image_on_canvas = self.canvas.create_image(self.offset_x, self.offset_y,
                                                            anchor=tk.NW, image=self.tk_img)
            self.canvas.tag_lower(self.image_on_canvas)

        self.render_canvas_fast_block_outline()

    def _do_zoom_render(self):
        """防抖回调：缩放操作停止后执行全量高精度重算"""
        self._zoom_debounce_id = None
        self.update_display_cache()
        self.render_canvas()

    def on_zoom_slider_change(self, val):
        """缩放滑块数值变动时回调 — 防抖优化，拖动中只做快速预览"""
        if self.img_opt is None:
            return
        self.zoom_scale = float(val) / 100.0
        self.zoom_lbl.config(text=f"{int(float(val))}%")

        # 立即快速预览（跳过大图混合）
        self._render_canvas_fast_zoom()

        # 防抖：停止操作80ms后才做全量高精度渲染
        if self._zoom_debounce_id is not None:
            self.root.after_cancel(self._zoom_debounce_id)
        self._zoom_debounce_id = self.root.after(80, self._do_zoom_render)

    def on_canvas_wheel_zoom(self, event):
        """鼠标 Ctrl + 滚轮缩放回调 — 防抖优化"""
        if self.img_opt is None:
            return
        step = 0.1
        if event.delta > 0:
            new_scale = self.zoom_scale + step
        else:
            new_scale = self.zoom_scale - step

        new_scale = max(0.1, min(new_scale, 5.0)) # 限制在 10% - 500%
        self.zoom_scale = new_scale

        # 同步更新滑块与标签显示
        if hasattr(self, 'zoom_slider'):
            self.zoom_slider.set(int(self.zoom_scale * 100))
        if hasattr(self, 'zoom_lbl'):
            self.zoom_lbl.config(text=f"{int(self.zoom_scale * 100)}%")

        # 立即快速预览
        self._render_canvas_fast_zoom()

        # 防抖
        if self._zoom_debounce_id is not None:
            self.root.after_cancel(self._zoom_debounce_id)
        self._zoom_debounce_id = self.root.after(120, self._do_zoom_render)

    def adjust_zoom_by_step(self, step_val):
        """点击加减按钮微调缩放比例"""
        if self.img_opt is None:
            return
        if hasattr(self, 'zoom_slider'):
            cur_val = self.zoom_slider.get()
            new_val = max(10, min(500, cur_val + step_val))
            self.zoom_slider.set(new_val)
            self.on_zoom_slider_change(new_val)

    def start_compare(self, event=None):
        """开始对比原图（按下按钮）"""
        if self.img_opt is None:
            return
        self.show_compare_orig = True
        self.render_canvas()
        self.update_status("对比原图视图中...")

    def stop_compare(self, event=None):
        """停止对比原图（释放按钮）"""
        if self.img_opt is None:
            return
        self.show_compare_orig = False
        self.render_canvas()
        self.update_status("已恢复编辑视图。")

    # ----------------------------------------------------
    # 12. 保存最终修复图像 (兼容中文系统路径)
    # ----------------------------------------------------
    def save_result(self):
        if self.img_opt is None:
            return
        
        save_path = filedialog.asksaveasfilename(defaultextension=".png",
                                                 filetypes=[("PNG 图像", "*.png"), 
                                                            ("JPEG 图像", "*.jpg"), 
                                                            ("所有文件", "*.*")])
        if not save_path:
            return
        
        self.update_status("正在以高画质无损导出图像...")
        self.root.update_idletasks()

        if self.feather_size > 0:
            ksize = self.feather_size * 2 + 1
            mask_blurred = cv2.GaussianBlur(self.mask, (ksize, ksize), 0)
        else:
            mask_blurred = self.mask

        alpha = mask_blurred.astype(np.float32) / 255.0
        alpha = np.expand_dims(alpha, axis=2)

        # 转换至物理线性空间进行 Alpha 融合 (Gamma = 2.2)，对齐 Web 端的 GPU 渲染质感，消除灰暗过渡边缘
        orig_linear = np.power(self.img_orig_aligned.astype(np.float32) / 255.0, 2.2)
        opt_linear = np.power(self.img_opt.astype(np.float32) / 255.0, 2.2)
        final_bgr_linear = orig_linear * alpha + opt_linear * (1.0 - alpha)
        
        # 还原回非线性 sRGB 空间
        final_bgr = np.power(final_bgr_linear, 1.0 / 2.2) * 255.0
        final_bgr = np.clip(final_bgr, 0, 255).astype(np.uint8)
        
        # 使用 try-except 精准捕获写入异常，解决 numpy tofile 返回 None 导致的误报失败 bug
        try:
            cv2.imencode(os.path.splitext(save_path)[1], final_bgr)[1].tofile(save_path)
            self.update_status(f"导出图像成功：{save_path}")
            messagebox.showinfo("无损保存成功", f"恭喜，图像已完成高解析度修复！\n保存至：{save_path}")
        except Exception as e:
            print("Save failed:", e)
            self.update_status("导出失败。")
            messagebox.showerror("错误", f"导出图像时遭遇写入异常，无法保存文件！\n异常原因: {e}")

    # ----------------------------------------------------
    # 13. 无边框窗口苹果风格辅助逻辑 (Windows 平台适配)
    # ----------------------------------------------------
    # ----------------------------------------------------
    # 13. 无边框窗口 Windows 风格辅助逻辑 (完美适配)
    # ----------------------------------------------------
    def setup_borderless_window(self):
        # 彻底移除系统默认的白色窗口标题栏和顶端多余细线边框，保证排版100%正确
        self.root.overrideredirect(True)
        self.apply_taskbar_and_shadow()

    def apply_taskbar_and_shadow(self):
        # 启用 DWM 窗口悬浮阴影，并将窗口强行注册到 Windows 任务栏和 Alt+Tab 切换中
        try:
            import ctypes
            from ctypes import windll
            
            self.root.update()
            hwnd = windll.user32.GetParent(self.root.winfo_id())
            if hwnd == 0:
                hwnd = self.root.winfo_id()
                
            class MARGINS(ctypes.Structure):
                _fields_ = [("cxLeftWidth", ctypes.c_int),
                            ("cxRightWidth", ctypes.c_int),
                            ("cyTopHeight", ctypes.c_int),
                            ("cyBottomHeight", ctypes.c_int)]
            margins = MARGINS(1, 1, 1, 1)
            windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
            
            # 设置窗口扩展样式：保留在任务栏和 Alt+Tab 切换界面中
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            
            style = windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = style & ~WS_EX_TOOLWINDOW  # 去除工具窗口属性，使其可以被 Alt+Tab 和任务栏显示
            style = style | WS_EX_APPWINDOW   # 注入应用窗口属性，使其常驻任务栏
            windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            
            # 刷新窗口样式展现
            windll.user32.ShowWindow(hwnd, 5) # SW_SHOW = 5
        except Exception as e:
            print("Apply shadow and taskbar style failed:", e)

    def start_window_drag(self, event):
        self.drag_offset_win_x = event.x_root - self.root.winfo_x()
        self.drag_offset_win_y = event.y_root - self.root.winfo_y()

    def drag_window(self, event):
        x = event.x_root - self.drag_offset_win_x
        y = event.y_root - self.drag_offset_win_y
        self.root.geometry(f"+{x}+{y}")

    def on_window_restore(self, event):
        # 当窗口从最小化状态恢复时，重新应用 overrideredirect(True) 并刷新任务栏及阴影样式
        self.root.overrideredirect(True)
        self.apply_taskbar_and_shadow()

    def on_controls_hover(self, event):
        scale = self.dpi_scale
        btn_w = int(46 * scale)
        canvas_w = int(138 * scale)
        x = event.x
        # 重置所有背景
        self.controls_canvas.itemconfig(self.bg_min, fill="#1c1c1e")
        self.controls_canvas.itemconfig(self.bg_max, fill="#1c1c1e")
        self.controls_canvas.itemconfig(self.bg_close, fill="#1c1c1e")
        
        if 0 <= x < btn_w:
            self.controls_canvas.itemconfig(self.bg_min, fill="#2d2d30")
        elif btn_w <= x < btn_w * 2:
            self.controls_canvas.itemconfig(self.bg_max, fill="#2d2d30")
        elif btn_w * 2 <= x <= canvas_w:
            self.controls_canvas.itemconfig(self.bg_close, fill="#e81123")

    def on_controls_leave(self, event):
        # 恢复默认背景
        self.controls_canvas.itemconfig(self.bg_min, fill="#1c1c1e")
        self.controls_canvas.itemconfig(self.bg_max, fill="#1c1c1e")
        self.controls_canvas.itemconfig(self.bg_close, fill="#1c1c1e")

    def on_controls_click(self, event):
        scale = self.dpi_scale
        btn_w = int(46 * scale)
        canvas_w = int(138 * scale)
        x = event.x
        if 0 <= x < btn_w:
            self.minimize_window()
        elif btn_w <= x < btn_w * 2:
            self.toggle_maximize()
        elif btn_w * 2 <= x <= canvas_w:
            self.root.destroy()

    def minimize_window(self):
        # 临时退出无边框状态以支持 Windows 原生的任务栏恢复与最小化交互
        self.root.overrideredirect(False)
        self.root.iconify()

    def toggle_maximize(self):
        if self.root.state() == "zoomed":
            self.root.state("normal")
        else:
            self.root.state("zoomed")
        self.update_max_button_icon()

    def update_max_button_icon(self):
        self.root.after(10, self._do_update_max_icon)

    def _do_update_max_icon(self):
        scale = self.dpi_scale
        line_w = max(1, int(1.2 * scale))
        # 清空原有最大化区域图形，并根据当前缩放状态精准手绘 Windows 原生符号
        try:
            self.controls_canvas.delete(self.sym_max)
            for item in self.sym_max_restore:
                self.controls_canvas.delete(item)
            self.sym_max_restore.clear()
        except Exception:
            pass
            
        if self.root.state() == "zoomed":
            # 精细手绘 Windows 11 双重叠方框还原图标 (Y轴中心为 16 * scale px)
            b1 = self.controls_canvas.create_rectangle(int(66 * scale), int(9 * scale), int(74 * scale), int(17 * scale), outline="#ffffff", width=line_w)
            b2 = self.controls_canvas.create_rectangle(int(64 * scale), int(11 * scale), int(72 * scale), int(19 * scale), outline="#ffffff", width=line_w)
            self.sym_max_restore = [b1, b2]
        else:
            # 精细手绘 Windows 11 单方框最大化图标 (Y轴中心为 16 * scale px)
            self.sym_max = self.controls_canvas.create_rectangle(int(64 * scale), int(11 * scale), int(74 * scale), int(21 * scale), outline="#ffffff", width=line_w)

    def check_cursor_edge(self, event):
        # 最大化状态下不需要缩放
        if self.root.state() == "zoomed":
            self.root.config(cursor="")
            self.resize_edge = None
            return
            
        # 使用 x_root 和 y_root 屏幕绝对坐标减去窗口物理偏移，1000% 纠正子组件冒泡的坐标偏差，确保向下拉伸和对角拉伸完美工作
        x = event.x_root - self.root.winfo_x()
        y = event.y_root - self.root.winfo_y()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        border = self.resize_border
        
        on_n = (y <= border)
        on_s = (y >= h - border)
        on_w = (x <= border)
        on_e = (x >= w - border)
        
        cursor = ""
        edge = None
        
        if on_n and on_w:
            cursor = "size_nw_se"
            edge = "nw"
        elif on_s and on_e:
            cursor = "size_nw_se"
            edge = "se"
        elif on_n and on_e:
            cursor = "size_ne_sw"
            edge = "ne"
        elif on_s and on_w:
            cursor = "size_ne_sw"
            edge = "sw"
        elif on_n:
            cursor = "size_ns"
            edge = "n"
        elif on_s:
            cursor = "size_ns"
            edge = "s"
        elif on_w:
            cursor = "size_we"
            edge = "w"
        elif on_e:
            cursor = "size_we"
            edge = "e"
            
        self.root.config(cursor=cursor)
        self.resize_edge = edge

    def start_window_resize(self, event):
        if self.resize_edge:
            self.resize_dragging = True
            self.resize_start_x = event.x_root
            self.resize_start_y = event.y_root
            self.resize_start_w = self.root.winfo_width()
            self.resize_start_h = self.root.winfo_height()
            self.resize_start_x_pos = self.root.winfo_x()
            self.resize_start_y_pos = self.root.winfo_y()
            return "break"

    def do_window_resize(self, event):
        if hasattr(self, 'resize_dragging') and self.resize_dragging:
            dx = event.x_root - self.resize_start_x
            dy = event.y_root - self.resize_start_y
            
            new_w = self.resize_start_w
            new_h = self.resize_start_h
            new_x = self.resize_start_x_pos
            new_y = self.resize_start_y_pos
            
            min_w = 1000
            min_h = 700
            
            edge = self.resize_edge
            
            if "e" in edge:
                new_w = max(min_w, self.resize_start_w + dx)
            if "s" in edge:
                new_h = max(min_h, self.resize_start_h + dy)
            if "w" in edge:
                possible_w = self.resize_start_w - dx
                if possible_w >= min_w:
                    new_w = possible_w
                    new_x = self.resize_start_x_pos + dx
            if "n" in edge:
                possible_h = self.resize_start_h - dy
                if possible_h >= min_h:
                    new_h = possible_h
                    new_y = self.resize_start_y_pos + dy
                    
            self.root.geometry(f"{new_w}x{new_h}+{new_x}+{new_y}")
            # 性能优化：移除 update_idletasks()，让系统自然重绘，避免同步阻塞
            return "break"

    def stop_window_resize(self, event):
        if hasattr(self, 'resize_dragging') and self.resize_dragging:
            self.resize_dragging = False
            self.root.config(cursor="")
            return "break"

if __name__ == "__main__":
    root = tk.Tk()
    app = TextFixerApp(root)
    root.update()
    app.update_display_cache()
    app.render_canvas()
    root.mainloop()
