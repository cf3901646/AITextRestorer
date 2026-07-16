# AITextRestorer - AI 图像中文变形自适应修复工具
[English](#english) | [简体中文](#简体中文-1)

---

## English

**AITextRestorer** is a lightweight desktop utility designed to restore distorted, garbled, or modified text (especially non-Latin characters like Chinese) caused by AI image enhancement models (such as super-resolution or AI-based upscalers). 

By blending the **structure of original text (lower resolution but correct content)** with **enhanced AI backgrounds (high resolution but incorrect text)** via high-precision image alignment and color transfer algorithms, AITextRestorer produces seamless, crystal-clear final images.

### Key Features
* **Pixel-Level Image Alignment**: Combines global feature-point alignment (ORB) with local region affine and homography transformations to ensure perfect registration between the original and AI-modified images.
* **Smart Color & Brightness Transfer**: Utilizes the Reinhard color transfer algorithm to adapt the color style and brightness distribution of original text patches to match the AI background, eliminating any patch seams.
* **Soft Edge Feathering**: Includes brush drawing/erasure tools with adjustable sizes and Gaussian Blur feathering for a seamless transition.
* **Apple-Style Dark UI**: An elegant, borderless interface with native Windows shadow and window management, fully responsive to High-DPI screens.

### Installation
Make sure you have Python 3.8+ installed. Run the following command to install the required libraries:
```bash
pip install -r requirements.txt
```

### Quick Start
1. Run the application:
   ```bash
   python main.py
   ```
2. Click **Load Original Image** and select the original low-res photo.
3. Click **Load AI-Enhanced Image** and select the photo processed by the AI model.
4. (Optional) Run **Global Feature Alignment** or draw localized **Text Alignment Blocks** to automatically register the text area.
5. Use the **Restore Brush** (🎨) to paint over the text. Adjust the **Feathering Size** to get a seamless blend.
6. Click **Export Lossless Image** (💾) to save your result.

---

## 简体中文

**AITextRestorer** 是一款专为修复 AI 图像增强模型（如超分辨率、画质修复模型等）导致的文字（特别是中文汉字）笔画变形、篡改、错乱而设计的轻量级桌面修复工具。

它通过高精度图像配准与色彩风格传递算法，将**原图中正确的文字结构（低清但内容正确）**与 **AI 增强后的高清背景（高清但文字损坏）**进行像素级无缝融合，从而得到画质清晰且文字信息绝对准确的最终图像。

### 核心功能
* **像素级自动对齐（配准）**：内置全局特征点匹配（ORB）和局部板块对齐（模板匹配、单应性透视变换、仿射变换），强力克服由于 AI 裁切或镜头畸变产生的像素错位。
* **自适应色彩与亮度迁移**：集成经典的 Reinhard 色彩传递算法，自动将原图文字切片的颜色与亮度风格迁移至 AI 图像，彻底消除拼合缝隙色差。
* **柔和边缘羽化**：配备涂抹与擦除画笔，支持高斯模糊（GaussianBlur）边缘羽化，使新老图交界处实现柔和自然的半透明渐变。
* **高分屏自适应与苹果风界面**：采用精心设计的扁平化暗色圆角主题，完美适配 Windows 高 DPI 显示，保留悬浮窗口阴影并支持原生任务栏管理。

### 安装要求
推荐使用 Python 3.8 及以上版本。在终端中运行以下命令安装所需依赖库：
```bash
pip install -r requirements.txt
```

### 快速使用指引
1. **启动程序**：
   ```bash
   python main.py
   ```
2. **导入照片**：依次点击 “导入原始清晰照片” 和 “导入 AI 修改后照片”。
3. **区域配准**：
   * 可以在需要还原的文字周围**拉框创建“文字板块”**，软件将自动利用模板匹配或 ORB 对该局部文字进行高精度的位置、尺度和色彩校正。
   * 您可以通过板块四角的 8 个手柄手动微调其大小与位置。
4. **涂抹还原**：切换到“还原笔刷”模式，在变形的文字上进行涂抹。通过调节“边缘羽化”滑块，使字体的边缘与高清背景自然交融。
5. **保存结果**：点击“导出最终无损图片”，即可无损保存修复后的高清图片。

---

## License
This project is licensed under the [MIT License](LICENSE).
