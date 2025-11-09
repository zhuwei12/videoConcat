# 视频合成工具 - 数字人+背景+音乐+字幕

这是一个用于合成数字人视频、背景视频、音乐和字幕的批处理工具。

## 功能特点

- ✅ 将数字人视频叠加到背景视频上
- ✅ 混合数字人原声和背景音乐
- ✅ 添加字幕（SRT格式）
- ✅ 支持批量处理多个视频
- ✅ 可自定义数字人视频位置（中心、顶部、底部、左、右）

## 环境要求

1. **Python 3.6+**
   - 下载地址: https://www.python.org/downloads/

2. **FFmpeg** (可自动安装)
   - **方式1 - 自动安装（推荐）**: 运行 `install_ffmpeg.bat` 或 `python install_ffmpeg.py`
   - **方式2 - 手动下载**: 
     - 下载地址: https://www.gyan.dev/ffmpeg/builds/
     - 选择: ffmpeg-release-essentials.zip
     - Windows用户: 下载后需要将ffmpeg.exe所在目录添加到系统PATH环境变量

## 使用方法

### 第零步：安装FFmpeg（首次使用）

#### 自动安装（推荐）：
双击运行 `install_ffmpeg.bat` 或执行：
```bash
python install_ffmpeg.py
```

脚本会自动下载并配置FFmpeg，无需手动设置环境变量。

#### 手动安装：
1. 访问 https://www.gyan.dev/ffmpeg/builds/
2. 下载 ffmpeg-release-essentials.zip
3. 解压到任意目录
4. 将 bin 目录添加到系统PATH

### 第一步：准备字幕文件

由于docx文件需要转换为SRT格式，请按以下格式创建字幕文件（例如 `subtitle.srt`）：

```srt
1
00:00:00,000 --> 00:00:03,500
第一句话的内容

2
00:00:03,500 --> 00:00:07,000
第二句话的内容

3
00:00:07,000 --> 00:00:10,500
第三句话的内容
```

**SRT格式说明：**
- 每个字幕块包含3部分：序号、时间范围、字幕文本
- 时间格式：`HH:MM:SS,毫秒`
- 字幕块之间用空行分隔

**转换工具推荐：**
- 在线转换: https://www.online-convert.com/
- 字幕编辑软件: Aegisub, Subtitle Edit

### 第二步：运行脚本

#### 方式1：一键处理（推荐，自动生成字幕）
双击运行 `quick_process.bat` 或执行：
```bash
python quick_process.py
```
**自动完成**: 文本转字幕 → 视频合成

#### 方式2：分步处理
1. **生成字幕**：
```bash
python auto_subtitle_generator.py
```

2. **合成视频**：
双击运行 `batch_process.bat` 或执行：
```bash
python video_composer.py
```

### 第三步：自定义配置

编辑 `quick_process.py` 或 `video_composer.py` 文件，修改配置部分：

```python
config = {
    'digital_human_video': '辣1.mp4',                        # 数字人视频
    'background_video': 'eda839de4cbad7dc1dae5ddf8282b6a8.mp4',  # 背景视频
    'music_audio': '古风仙音.mp3',                           # 背景音乐
    'text_file': '1辣音族.docx',                             # 文本文件（.txt/.docx）
    'subtitle_file': 'subtitle.srt',                         # 字幕文件
    'output_file': 'output_final.mp4',                       # 输出文件名
    'overlay_position': 'center'  # 数字人位置: center/top/bottom/left/right
}
```

## 自动字幕生成

### 功能特点
- ✅ 自动从DOCX/TXT提取文本
- ✅ 根据视频时长自动分配字幕时间
- ✅ 智能分割过长文本
- ✅ 支持多种文本编码

### 使用方法

**独立使用字幕生成工具**：
```bash
python auto_subtitle_generator.py
```

**程序会询问**：
1. 文本文件路径（.docx或.txt）
2. 视频文件路径（用于自动计算时长）
3. 输出SRT文件名

**自动计算时长**：如果提供视频文件，程序会自动分析视频时长，并平均分配给每行字幕。

**手动设置时长**：不提供视频文件时，可以手动指定每行字幕的持续时间。

### 字幕时间调整

生成的字幕可能需要微调，建议使用：
- **Aegisub**：专业字幕编辑软件
- **Subtitle Edit**：开源字幕编辑工具

## 批量处理

如需批量处理多个视频，可以在 `video_composer.py` 中取消注释批量处理部分：

```python
batch_config = [
    {
        'digital_human_video': '辣1.mp4',
        'background_video': 'eda839de4cbad7dc1dae5ddf8282b6a8.mp4',
        'music_audio': '古风仙音.mp3',
        'subtitle_file': 'subtitle1.srt',
        'output_file': 'output1.mp4',
        'overlay_position': 'center'
    },
    {
        'digital_human_video': '数字人2.mp4',
        'background_video': '背景2.mp4',
        'music_audio': '音乐2.mp3',
        'subtitle_file': 'subtitle2.srt',
        'output_file': 'output2.mp4',
        'overlay_position': 'bottom'
    },
    # 添加更多...
]

composer.batch_process(batch_config)
```

## 输出参数说明

- 视频编码: H.264 (libx264)
- 视频质量: CRF 23 (高质量)
- 音频编码: AAC
- 音频比特率: 192kbps
- 视频时长: 以最短的输入为准

## 常见问题

### 1. FFmpeg未找到
- **快速解决**: 运行 `install_ffmpeg.bat` 自动安装（推荐）
- **手动解决**: 
  - 下载FFmpeg: https://www.gyan.dev/ffmpeg/builds/
  - 解压到任意目录
  - 添加到系统PATH: 右键"此电脑" -> 属性 -> 高级系统设置 -> 环境变量 -> 编辑Path
- **便携模式**: 脚本会自动检测 `ffmpeg_portable` 目录中的FFmpeg

### 2. 字幕不显示
- **检查**: 字幕文件格式是否为UTF-8编码的SRT格式
- **检查**: 时间码是否与视频内容匹配

### 3. 音频不同步
- **调整**: 修改SRT文件中的时间码
- **工具**: 使用Aegisub等字幕编辑软件进行时间轴调整

### 4. 视频质量问题
- 修改`-crf`参数（18-28，数值越小质量越高，文件越大）
- 修改`-preset`参数（ultrafast/fast/medium/slow/veryslow）

## 文件结构

```
videoConcat/
├── 辣1.mp4                                    # 数字人视频
├── eda839de4cbad7dc1dae5ddf8282b6a8.mp4      # 背景视频
├── 古风仙音.mp3                               # 背景音乐
├── 1辣音族.docx                               # 原始字幕文档
├── subtitle.srt                               # 字幕文件（自动生成）
├── video_composer.py                          # 视频合成脚本
├── batch_process.bat                          # 视频合成批处理
├── auto_subtitle_generator.py                 # 自动字幕生成脚本 ⭐新增
├── quick_process.py                           # 一键处理脚本 ⭐新增
├── quick_process.bat                          # 一键处理批处理 ⭐新增
├── install_ffmpeg.py                          # FFmpeg自动安装脚本
├── install_ffmpeg.bat                         # FFmpeg安装批处理文件
├── docx_to_srt_helper.py                      # 字幕转换辅助工具
├── ffmpeg_portable/                           # FFmpeg便携版目录（自动创建）
├── ffmpeg_config.txt                          # FFmpeg配置文件（自动生成）
├── README.md                                  # 使用说明
└── output_final.mp4                           # 输出视频（生成）
```

## 技术说明

本工具使用FFmpeg的以下功能：
- **overlay**: 视频叠加滤镜
- **amix**: 音频混合滤镜
- **subtitles**: 字幕烧录滤镜

## 许可证

MIT License




网页可视化应用：streamlit run web_video_composer.py