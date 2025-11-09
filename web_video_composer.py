#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
视频合成Web界面
使用Streamlit创建，支持上传视频、AI抠像、合成
"""

import streamlit as st
import os
import sys
import subprocess
from pathlib import Path
import tempfile
import shutil

# 设置Windows下的编码环境，避免subprocess编码错误
if sys.platform == 'win32':
    os.environ['PYTHONIOENCODING'] = 'utf-8'

# 设置页面配置
st.set_page_config(
    page_title="视频合成工具",
    page_icon="🎬",
    layout="wide"
)

class VideoComposer:
    def __init__(self):
        self.workspace = Path(__file__).parent
        self.ffmpeg_dir = self.workspace / "ffmpeg_portable" / "bin"
        self.ffmpeg_cmd = self.find_ffmpeg()
        self.temp_dir = self.workspace / "temp_uploads"
        self.temp_dir.mkdir(exist_ok=True)
        
    def find_ffmpeg(self):
        """查找FFmpeg"""
        if self.ffmpeg_dir.exists():
            return str(self.ffmpeg_dir / "ffmpeg.exe")
        return 'ffmpeg'
    
    def check_ai_dependencies(self):
        """检查AI抠像依赖"""
        try:
            from rembg import remove
            import cv2
            import numpy as np
            return True, None
        except ImportError as e:
            return False, str(e)
    
    def ai_remove_background(self, input_video, output_video, progress_bar=None, status_text=None, 
                             fast_mode=False, frame_skip=1, process_scale=1.0, model_name="silueta",
                             progress_callback=None):
        """使用AI去除背景
        
        Args:
            input_video: 输入视频路径
            output_video: 输出视频路径
            progress_bar: 进度条
            status_text: 状态文本
            fast_mode: 快速模式（仅用于显示，实际处理固定为原始分辨率）
            frame_skip: 跳帧数（1=每帧都处理，2=每2帧处理1帧，依此类推）
            process_scale: 处理时的缩放比例（已固定为1.0，不再支持缩放）
            model_name: 模型名称，可选: "silueta"（最快，精度较低）、"u2net"（较快）、"u2net_human_seg"（默认，最慢但最精确）
        """
        try:
            from rembg import remove, new_session
            import cv2
            import numpy as np
        except ImportError:
            return False, "缺少AI抠像依赖，请先安装：pip install rembg opencv-python onnxruntime"
        
        # 创建模型会话（使用更快的模型）
        try:
            session = new_session(model_name)
        except Exception as e:
            # 如果模型不存在，使用默认模型
            print(f"警告: 无法加载模型 {model_name}，使用默认模型: {e}")
            session = None
        
        if status_text:
            status_text.text("正在打开视频...")
        
        cap = cv2.VideoCapture(str(input_video))
        if not cap.isOpened():
            return False, "无法打开视频文件"
        
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        # 计算处理时的分辨率（固定为原始分辨率）
        # process_scale 固定为 1.0，不再支持缩放
        process_width = width
        process_height = height
        
        if status_text:
            mode_info = "快速模式" if fast_mode else "标准模式"
            skip_info = f"跳帧: {frame_skip}" if frame_skip > 1 else ""
            status_text.text(f"视频信息: {width}x{height}, {fps}fps, {total_frames}帧 | {mode_info} {skip_info} | 处理分辨率: {process_width}x{process_height}")
        
        # 创建临时输出（支持透明通道）
        temp_output = str(self.temp_dir / "temp_ai_output.avi")
        # 使用XVID编码器，支持4通道
        fourcc = cv2.VideoWriter_fourcc(*'XVID')
        # 注意：OpenCV的VideoWriter不支持直接写入带alpha通道的视频
        # 我们需要先保存为PNG序列，然后用FFmpeg合成
        # 或者使用FFmpeg直接处理
        frames_dir = self.temp_dir / "ai_frames"
        frames_dir.mkdir(exist_ok=True)
        
        # 检查已存在的帧文件，实现断点续传
        existing_frames = sorted([f for f in frames_dir.glob("frame_*.png")])
        start_frame = 0
        last_processed_frame = None  # 用于存储上一帧的处理结果（用于跳帧时的插值）
        processed_count = 0
        
        if existing_frames:
            # 找到最后一个已处理的帧编号
            last_frame_file = existing_frames[-1]
            try:
                # 从文件名提取帧编号：frame_010262.png -> 10262
                frame_num_str = last_frame_file.stem.split('_')[1]
                start_frame = int(frame_num_str) + 1
                
                # 加载最后一帧的处理结果，用于跳帧时的插值
                last_frame_img = cv2.imread(str(last_frame_file), cv2.IMREAD_UNCHANGED)
                if last_frame_img is not None:
                    last_processed_frame = last_frame_img.copy()
                
                # 统计已处理的帧数（只统计实际AI处理的帧，不包括跳过的帧）
                for frame_file in existing_frames:
                    frame_num = int(frame_file.stem.split('_')[1])
                    if frame_num % frame_skip == 0:  # 只统计实际处理的帧
                        processed_count += 1
                
                if status_text:
                    status_text.text(f"检测到已处理到第 {start_frame-1} 帧，将从第 {start_frame} 帧继续处理...")
                print(f"断点续传: 已处理到第 {start_frame-1} 帧，从第 {start_frame} 帧继续")
            except (ValueError, IndexError) as e:
                print(f"解析已存在帧文件失败: {e}，从头开始处理")
                start_frame = 0
        
        # 如果从断点继续，需要将视频读取位置跳到对应帧
        if start_frame > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        
        frame_count = start_frame
        
        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                
                # 检查帧文件是否已存在（断点续传时可能已存在）
                frame_file = frames_dir / f"frame_{frame_count:06d}.png"
                if frame_file.exists():
                    # 如果帧文件已存在，跳过处理，直接读取用于跳帧插值
                    existing_frame = cv2.imread(str(frame_file), cv2.IMREAD_UNCHANGED)
                    if existing_frame is not None:
                        last_processed_frame = existing_frame.copy()
                    frame_count += 1
                    # 更新进度显示
                    frame_progress = frame_count / total_frames if total_frames > 0 else 0
                    if status_text and frame_count % 10 == 0:
                        progress = frame_count * 100 // total_frames if total_frames > 0 else 0
                        status_text.text(f"AI抠像处理中... {frame_count}/{total_frames} ({progress}%) | 已处理: {processed_count}帧 [跳过已存在帧]")
                    if progress_bar:
                        progress_bar.progress(frame_progress)
                    if progress_callback:
                        callback_progress = 0.2 + frame_progress * 0.6
                        callback_status = f"AI抠像处理中... {frame_count}/{total_frames} ({int(frame_progress*100)}%) | 已处理: {processed_count}帧 [跳过已存在帧]"
                        progress_callback(callback_status, callback_progress)
                    continue
                
                # 决定是否处理这一帧
                should_process = (frame_count % frame_skip == 0)
                
                # 更新进度（每10帧或每帧更新一次）
                frame_progress = frame_count / total_frames if total_frames > 0 else 0
                
                if status_text and frame_count % 10 == 0:
                    progress = frame_count * 100 // total_frames if total_frames > 0 else 0
                    status_text.text(f"AI抠像处理中... {frame_count}/{total_frames} ({progress}%) | 已处理: {processed_count}帧")
                
                if progress_bar:
                    progress_bar.progress(frame_progress)
                
                # 调用进度回调函数（用于并发处理时的状态更新）
                # 进度范围：0.0-0.8（处理帧），0.8-1.0（合成视频）
                if progress_callback:
                    # 处理帧的进度占80%，合成视频占20%
                    callback_progress = 0.2 + frame_progress * 0.6  # 从0.2到0.8
                    callback_status = f"AI抠像处理中... {frame_count}/{total_frames} ({int(frame_progress*100)}%) | 已处理: {processed_count}帧"
                    progress_callback(callback_status, callback_progress)
                
                # AI去除背景
                if should_process:
                    try:
                        # 固定使用原始分辨率处理（process_scale固定为1.0）
                        # 转换为RGB格式（rembg需要RGB输入）
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        
                        # rembg返回RGBA格式的PIL Image或numpy数组
                        # 使用指定的模型会话（如果可用）
                        if session is not None:
                            output = remove(frame_rgb, session=session)
                        else:
                            output = remove(frame_rgb)
                    except Exception as e:
                        # 如果处理失败，使用原帧
                        output = None
                        print(f"处理帧 {frame_count} 时出错: {e}")
                else:
                    # 跳过的帧：使用上一帧的结果（简单复制）
                    output = None
                
                # 处理输出
                try:
                    if output is not None:
                        # 确保output是numpy数组
                        if not isinstance(output, np.ndarray):
                            from PIL import Image
                            if isinstance(output, Image.Image):
                                output = np.array(output)
                        
                        # rembg返回的是RGBA格式（RGB + Alpha通道）
                        # cv2.imwrite需要BGRA格式，所以需要转换
                        if len(output.shape) == 3 and output.shape[2] == 4:  # RGBA
                            # 分离RGB和Alpha
                            rgb = output[:, :, :3]  # RGB通道
                            alpha = output[:, :, 3]  # Alpha通道（2维）
                            # RGB转BGR
                            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                            # 确保alpha是3维（H, W, 1）以便合并
                            if len(alpha.shape) == 2:
                                alpha = alpha[:, :, np.newaxis]
                            # 合并BGR和Alpha为BGRA
                            bgra = np.concatenate([bgr, alpha], axis=2)
                        elif len(output.shape) == 3 and output.shape[2] == 3:  # RGB（没有alpha，不应该发生）
                            # 如果没有alpha通道，添加一个不透明的alpha
                            bgr = cv2.cvtColor(output, cv2.COLOR_RGB2BGR)
                            alpha = np.ones((bgr.shape[0], bgr.shape[1], 1), dtype=bgr.dtype) * 255
                            bgra = np.concatenate([bgr, alpha], axis=2)
                        else:
                            # 如果格式不对，使用原帧
                            print(f"警告: 意外的输出形状 {output.shape}, 使用原帧")
                            bgra = cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)
                        
                        last_processed_frame = bgra.copy()  # 保存这一帧，用于跳帧时的插值
                    else:
                        # 使用上一帧的结果（跳帧情况）
                        if last_processed_frame is not None:
                            bgra = last_processed_frame.copy()
                        else:
                            # 如果还没有处理过任何帧，使用原帧
                            bgra = cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)
                    
                    # 保存为PNG（支持透明通道）
                    # 使用较低的PNG压缩级别以加快保存速度（0-9，数字越大压缩越多但越慢）
                    success = cv2.imwrite(str(frame_file), bgra, [cv2.IMWRITE_PNG_COMPRESSION, 1])
                    if not success:
                        raise ValueError(f"保存PNG失败: {frame_file}")
                    if should_process:
                        processed_count += 1
                except Exception as e:
                    # 如果处理失败，使用原帧（转为BGRA，但alpha全为255，不透明）
                    frame_bgra = cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)
                    frame_file = frames_dir / f"frame_{frame_count:06d}.png"
                    cv2.imwrite(str(frame_file), frame_bgra)
                    print(f"处理帧 {frame_count} 时出错: {e}")
                
                frame_count += 1
            
            cap.release()
            
            # 使用FFmpeg从PNG序列合成视频（支持透明通道）
            if status_text:
                status_text.text("正在合成视频（从PNG序列）...")
            
            # 更新进度回调：合成视频阶段（0.8-1.0）
            if progress_callback:
                progress_callback("正在合成视频（从PNG序列）...", 0.8)
            
            # 检查原始视频是否有音频轨道
            cmd_check_audio = [
                self.ffmpeg_cmd.replace('ffmpeg.exe', 'ffprobe.exe') if 'ffmpeg.exe' in self.ffmpeg_cmd else 'ffprobe',
                '-v', 'error',
                '-select_streams', 'a:0',
                '-show_entries', 'stream=codec_type',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(input_video)
            ]
            
            try:
                result_audio = subprocess.run(cmd_check_audio, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=5)
                has_audio = bool(result_audio.stdout.strip())
            except:
                has_audio = False  # 默认假设没有音频
            
            # 检查输出格式，选择支持透明的编码器
            output_ext = Path(output_video).suffix.lower()
            
            frame_pattern = str(frames_dir / "frame_%06d.png")
            
            if output_ext == '.mov':
                # MOV格式：使用qtrle编码器（支持透明通道，无损）
                if has_audio:
                    # 如果有音频，从原始视频提取音频并添加到输出
                    cmd = [
                        self.ffmpeg_cmd,
                        '-r', str(fps),  # 帧率
                        '-i', frame_pattern,
                        '-i', str(input_video),  # 原始视频（用于提取音频）
                        '-c:v', 'qtrle',  # QuickTime Animation编码器，支持透明通道
                        '-c:a', 'aac',  # 音频编码器
                        '-b:a', '192k',  # 音频比特率
                        '-map', '0:v',  # 映射视频流（PNG序列）
                        '-map', '1:a',  # 映射音频流（原始视频）
                        '-shortest',  # 以最短流为准
                        '-y',
                        str(output_video)
                    ]
                else:
                    # 没有音频，只处理视频
                    cmd = [
                        self.ffmpeg_cmd,
                        '-r', str(fps),  # 帧率
                        '-i', frame_pattern,
                        '-c:v', 'qtrle',  # QuickTime Animation编码器，支持透明通道
                        '-y',
                        str(output_video)
                    ]
            elif output_ext == '.webm':
                # WebM格式：使用libvpx-vp9编码器（支持透明通道）
                if has_audio:
                    cmd = [
                        self.ffmpeg_cmd,
                        '-r', str(fps),  # 帧率
                        '-i', frame_pattern,
                        '-i', str(input_video),  # 原始视频（用于提取音频）
                        '-c:v', 'libvpx-vp9',  # VP9编码器，支持透明通道
                        '-pix_fmt', 'yuva420p',  # 透明通道格式
                        '-crf', '30',  # 质量设置（0-63，越小质量越好）
                        '-b:v', '0',  # 使用CRF模式
                        '-c:a', 'libopus',  # WebM格式使用Opus音频编码
                        '-b:a', '192k',
                        '-map', '0:v',
                        '-map', '1:a',
                        '-shortest',
                        '-y',
                        str(output_video)
                    ]
                else:
                    cmd = [
                        self.ffmpeg_cmd,
                        '-r', str(fps),  # 帧率
                        '-i', frame_pattern,
                        '-c:v', 'libvpx-vp9',  # VP9编码器，支持透明通道
                        '-pix_fmt', 'yuva420p',  # 透明通道格式
                        '-crf', '30',  # 质量设置（0-63，越小质量越好）
                        '-b:v', '0',  # 使用CRF模式
                        '-y',
                        str(output_video)
                    ]
            else:
                # 其他格式（如.mp4）：改为.mov格式（libx264不支持透明通道）
                # 或者使用PNG编码（文件会很大）
                output_video_mov = str(Path(output_video).with_suffix('.mov'))
                if has_audio:
                    cmd = [
                        self.ffmpeg_cmd,
                        '-r', str(fps),  # 帧率
                        '-i', frame_pattern,
                        '-i', str(input_video),  # 原始视频（用于提取音频）
                        '-c:v', 'qtrle',  # QuickTime Animation编码器，支持透明通道
                        '-c:a', 'aac',  # 音频编码器
                        '-b:a', '192k',  # 音频比特率
                        '-map', '0:v',  # 映射视频流（PNG序列）
                        '-map', '1:a',  # 映射音频流（原始视频）
                        '-shortest',  # 以最短流为准
                        '-y',
                        output_video_mov
                    ]
                else:
                    cmd = [
                        self.ffmpeg_cmd,
                        '-r', str(fps),  # 帧率
                        '-i', frame_pattern,
                        '-c:v', 'qtrle',  # QuickTime Animation编码器，支持透明通道
                        '-y',
                        output_video_mov
                    ]
                output_video = output_video_mov
            
            result = subprocess.run(cmd, check=True, capture_output=True, encoding='utf-8', errors='ignore')
            
            # 更新进度回调：合成完成
            if progress_callback:
                progress_callback("✅ AI抠像完成", 1.0)
            
            # 清理临时文件
            if frames_dir.exists():
                shutil.rmtree(frames_dir, ignore_errors=True)
            
            # 返回成功状态和消息（output_video已更新为实际路径）
            return True, f"成功处理 {processed_count} 帧"
            
        except Exception as e:
            cap.release()
            if frames_dir.exists():
                shutil.rmtree(frames_dir, ignore_errors=True)
            return False, f"处理失败: {str(e)}"
    
    def chromakey_remove_background(self, input_video, output_video, color="0x00FF00", similarity=0.3, blend=0.1, progress_bar=None, status_text=None):
        """使用色度键（Chroma Key）快速去除背景（适合纯色背景）
        
        Args:
            input_video: 输入视频路径
            output_video: 输出视频路径
            color: 要去除的背景颜色（默认绿色，格式：0xRRGGBB）
            similarity: 颜色相似度阈值（0.0-1.0，越小越严格）
            blend: 边缘混合程度（0.0-1.0，越小边缘越硬）
            progress_bar: 进度条
            status_text: 状态文本
        """
        try:
            import subprocess
            import os
            from pathlib import Path
            
            if status_text:
                status_text.text("正在使用色度键去除背景...")
            
            # 检查输入视频是否有音频
            cmd_probe_audio = [
                self.ffmpeg_cmd.replace('ffmpeg.exe', 'ffprobe.exe') if 'ffmpeg.exe' in self.ffmpeg_cmd else 'ffprobe',
                '-v', 'error',
                '-select_streams', 'a:0',
                '-show_entries', 'stream=codec_name',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(input_video)
            ]
            result_audio = subprocess.run(cmd_probe_audio, capture_output=True, text=True, encoding='utf-8', errors='ignore')
            has_audio = bool(result_audio.stdout.strip())
            
            # 使用FFmpeg的chromakey滤镜去除背景
            # 输出格式使用.mov（qtrle编码支持透明通道）
            output_video_mov = str(Path(output_video).with_suffix('.mov'))
            
            cmd = [
                self.ffmpeg_cmd,
                '-i', str(input_video),
                '-vf', f'chromakey={color}:similarity={similarity}:blend={blend},format=yuva420p',
                '-c:v', 'qtrle',  # QuickTime Animation编码器，支持透明通道
                '-y',
                output_video_mov
            ]
            
            # 如果有音频，保留音频
            if has_audio:
                cmd.insert(-2, '-c:a')  # 在-y之前插入
                cmd.insert(-2, 'copy')  # 音频直接复制
                cmd.insert(-2, '-map')
                cmd.insert(-2, '0:a')
                cmd.insert(-2, '-map')
                cmd.insert(-2, '0:v')
            
            if status_text:
                status_text.text("正在处理视频...")
            
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=300)
            
            if result.returncode != 0:
                error_msg = result.stderr if result.stderr else "未知错误"
                return False, f"色度键处理失败: {error_msg[:200]}"
            
            # 如果原始输出是.mov，需要复制回原始路径（如果不同）
            if output_video_mov != str(output_video) and Path(output_video_mov).exists():
                import shutil
                shutil.copy2(output_video_mov, output_video)
                os.remove(output_video_mov)
            
            return True, f"色度键处理完成（颜色: {color}, 相似度: {similarity}）"
            
        except subprocess.TimeoutExpired:
            return False, "处理超时"
        except Exception as e:
            return False, f"处理失败: {str(e)}"
    
    def compose_video(self, person_video, background_video, music_file, output_video, 
                     scale=1.0, position="bottom", music_volume=0.1, progress_bar=None, status_text=None):
        """合成视频"""
        try:
            # 获取人物视频时长
            if status_text:
                status_text.text("正在获取视频信息...")
            
            cmd_probe = [
                self.ffmpeg_cmd.replace('ffmpeg.exe', 'ffprobe.exe') if 'ffmpeg.exe' in self.ffmpeg_cmd else 'ffprobe',
                '-v', 'error',
                '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(person_video)
            ]
            
            result = subprocess.run(cmd_probe, capture_output=True, text=True, encoding='utf-8', errors='ignore')
            duration = float(result.stdout.strip()) if result.stdout.strip() else 60
            
            # 构建滤镜链
            if status_text:
                status_text.text("正在构建视频合成滤镜...")
            
            # 计算位置
            if position == "center":
                overlay_pos = "(W-w)/2:(H-h)/2"
            elif position == "bottom":
                overlay_pos = "(W-w)/2:H-h"
            elif position == "top":
                overlay_pos = "(W-w)/2:0"
            else:
                overlay_pos = "(W-w)/2:(H-h)/2"
            
            # 检查人物视频是否有alpha通道
            # 更严格的检测：只检查明确支持alpha的格式
            cmd_check_alpha = [
                self.ffmpeg_cmd.replace('ffmpeg.exe', 'ffprobe.exe') if 'ffmpeg.exe' in self.ffmpeg_cmd else 'ffprobe',
                '-v', 'error',
                '-select_streams', 'v:0',
                '-show_entries', 'stream=pix_fmt',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(person_video)
            ]
            
            has_alpha = False
            try:
                result_alpha = subprocess.run(cmd_check_alpha, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=5)
                pix_fmt = result_alpha.stdout.strip().lower()
                # 只检查明确支持alpha通道的格式（更严格）
                # yuva420p, yuva422p, yuva444p, rgba, bgra等
                alpha_formats = ['yuva420p', 'yuva422p', 'yuva444p', 'rgba', 'bgra', 'abgr', 'argb']
                has_alpha = any(fmt in pix_fmt for fmt in alpha_formats)
            except:
                # 如果检测失败，假设没有alpha通道（更安全）
                has_alpha = False
            
            # 构建视频滤镜链
            # 优先在存在透明通道时仅对alpha边缘做轻微羽化，避免整体人物发糊
            if has_alpha:
                # 实现边缘模糊：提取alpha通道并模糊，然后合并回RGB
                # 使用split确保从同一源分离RGB和Alpha，避免格式不匹配
                filter_complex = (
                    f'[1:v]scale=iw*{scale}:ih*{scale},format=rgba[scaled];'  # 缩放并确保RGBA格式
                    f'[scaled]split=2[scaled_rgb][scaled_alpha];'  # 分离为RGB和Alpha两个流
                    f'[scaled_rgb]format=rgb24[scaled_rgb24];'  # RGB转为rgb24格式（alphamerge要求）
                    f'[scaled_alpha]alphaextract,format=gray8[alpha_mask];'  # 提取alpha并转为gray8格式
                    f'[alpha_mask]gblur=sigma=1[alpha_soft];'  # 对alpha边缘进行轻微模糊（边缘羽化）
                    f'[scaled_rgb24][alpha_soft]alphamerge,format=yuva420p[scaled_feathered];'  # 合并回带软化边缘的alpha
                    f'[0:v][scaled_feathered]overlay={overlay_pos}[v]'  # 叠加到背景
                )
            else:
                # 没有alpha时，保留极轻的整体模糊以柔化硬边（尽量小）
                filter_complex = (
                    f'[1:v]scale=iw*{scale}:ih*{scale}[scaled];'  # 缩放
                    f'[scaled]gblur=sigma=0.5[scaled_feathered];'  # 非alpha素材，尽可能小的整体柔化
                    f'[0:v][scaled_feathered]overlay={overlay_pos}[v]'  # 叠加
                )
            
            # 构建命令
            cmd = [
                self.ffmpeg_cmd,
                '-stream_loop', '-1',
                '-i', str(background_video),
                '-i', str(person_video),
            ]
            
            # 检查人物视频是否有音频轨道
            cmd_check_audio = [
                self.ffmpeg_cmd.replace('ffmpeg.exe', 'ffprobe.exe') if 'ffmpeg.exe' in self.ffmpeg_cmd else 'ffprobe',
                '-v', 'error',
                '-select_streams', 'a:0',
                '-show_entries', 'stream=codec_type',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(person_video)
            ]
            
            try:
                result_audio = subprocess.run(cmd_check_audio, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=5)
                has_person_audio = bool(result_audio.stdout.strip())
            except:
                has_person_audio = True  # 默认假设有音频
            
            # 处理音频
            has_music = music_file and os.path.exists(music_file)
            audio_args = []
            
            if has_music:
                cmd.extend(['-stream_loop', '-1', '-i', str(music_file)])
                # 计算fade out开始时间，确保不会小于0
                fade_out_start = max(0, duration - 1)
                fade_out_duration = min(1, duration)  # 如果视频很短，fade out时间不超过视频长度
                if has_person_audio:
                    # 人物有音频 + 背景音乐：混合
                    filter_complex += (
                        f';[2:a]volume={music_volume},afade=t=in:st=0:d=1,afade=t=out:st={fade_out_start}:d={fade_out_duration}[music];'
                        f'[1:a][music]amix=inputs=2:duration=first[a]'
                    )
                    audio_map = '[a]'
                else:
                    # 人物无音频 + 背景音乐：只用音乐
                    filter_complex += (
                        f';[2:a]volume={music_volume},afade=t=in:st=0:d=1,afade=t=out:st={fade_out_start}:d={fade_out_duration}[a]'
                    )
                    audio_map = '[a]'
            else:
                # 没有背景音乐
                if has_person_audio:
                    audio_map = '[1:a]'
                else:
                    # 人物视频也没有音频，不添加音频轨道
                    audio_map = None
            
            # 添加滤镜和映射
            cmd.extend([
                '-filter_complex', filter_complex,
                '-map', '[v]',
            ])
            
            if audio_map:
                cmd.extend(['-map', audio_map])
            
            # 添加进度输出参数，让FFmpeg输出进度信息
            cmd.extend([
                '-progress', 'pipe:1',  # 输出进度到stdout
                '-stats_period', '0.5',  # 每0.5秒更新一次进度
            ])
            
            cmd.extend([
                '-c:v', 'libx264',
                '-preset', 'medium',
                '-crf', '23',
            ])
            
            if audio_map:
                cmd.extend([
                    '-c:a', 'aac',
                    '-b:a', '192k',
                ])
            
            # 添加时长限制，确保以人物视频长度为准
            # 使用-t参数明确指定输出时长
            cmd.extend([
                '-t', str(duration),  # 明确指定输出时长（秒）
                '-shortest',  # 额外的保护，以最短流为准
                '-y',
                str(output_video)
            ])
            
            if status_text:
                status_text.text("正在合成视频（这可能需要几分钟）...")
            
            if progress_bar:
                progress_bar.progress(0.8)
            
            # 执行合成 - 实时显示进度
            # 使用stderr=subprocess.STDOUT来捕获FFmpeg的进度输出
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,  # 合并stderr到stdout，FFmpeg的进度在stderr
                text=True,
                encoding='utf-8',
                errors='ignore',
                universal_newlines=True,
                bufsize=1  # 行缓冲
            )
            
            # 实时读取输出并显示进度
            output_lines = []
            last_update_time = 0
            import time
            
            # 解析进度信息
            current_time = None
            current_frame = None
            
            if status_text:
                status_text.text(f"正在合成视频... (预计时长: {duration:.1f}秒)")
            
            # 逐行读取输出
            while True:
                try:
                    output = process.stdout.readline()
                    if output == '' and process.poll() is not None:
                        break
                    if output:
                        line = output.strip()
                        output_lines.append(line)
                        
                        # 解析FFmpeg进度输出
                        if 'out_time_ms=' in line:
                            try:
                                # 提取时间戳（微秒）
                                time_ms = int(line.split('=')[1])
                                current_time = time_ms / 1000000.0  # 转换为秒
                                
                                # 检查是否超过预期时长（允许1秒误差）
                                if current_time > duration + 1:
                                    # 如果超过预期时长，可能是shortest参数失效
                                    if status_text:
                                        status_text.text(f"⚠️ 警告: 处理时间({current_time:.1f}秒)超过预期({duration:.1f}秒)，可能卡住了")
                            except:
                                pass
                        elif 'frame=' in line:
                            try:
                                current_frame = int(line.split('=')[1])
                            except:
                                pass
                        elif 'progress=' in line:
                            # 进度完成标志
                            progress = line.split('=')[1]
                            if progress == 'end':
                                break
                        
                        # 每1秒更新一次状态（避免太频繁）
                        current_timestamp = time.time()
                        if current_timestamp - last_update_time > 1.0:
                            if current_time is not None:
                                # 格式化时间并显示进度百分比
                                minutes = int(current_time // 60)
                                seconds = int(current_time % 60)
                                time_str = f"{minutes:02d}:{seconds:02d}"
                                
                                # 计算进度百分比
                                progress_pct = min(100, int((current_time / duration) * 100)) if duration > 0 else 0
                                
                                status_msg = f"正在合成视频... {time_str} / {duration:.1f}秒 ({progress_pct}%)"
                                if current_frame is not None:
                                    status_msg += f" [帧: {current_frame}]"
                                if status_text:
                                    status_text.text(status_msg)
                                
                                # 更新进度条
                                if progress_bar and duration > 0:
                                    progress_value = min(0.95, current_time / duration)  # 最多到95%，完成时再设100%
                                    progress_bar.progress(progress_value)
                                
                                last_update_time = current_timestamp
                            elif current_frame is not None:
                                if status_text:
                                    status_text.text(f"正在合成视频... 已处理: {current_frame} 帧")
                                last_update_time = current_timestamp
                except Exception as e:
                    # 如果读取出错，继续等待进程完成
                    if process.poll() is not None:
                        break
                    continue
            
            # 获取剩余输出
            try:
                remaining_output, _ = process.communicate(timeout=1)
                if remaining_output:
                    output_lines.extend(remaining_output.strip().split('\n'))
            except:
                pass  # 如果communicate超时，继续
            
            stdout = '\n'.join(output_lines)
            stderr = stdout  # 因为stderr已经合并到stdout
            
            if process.returncode == 0:
                if progress_bar:
                    progress_bar.progress(1.0)
                return True, "合成成功"
            else:
                # 提取有用的错误信息（跳过FFmpeg版本信息）
                error_lines = stderr.split('\n')
                # 找到实际错误信息（通常在"Error"或"failed"等关键词之后）
                error_msg = ""
                for i, line in enumerate(error_lines):
                    if any(keyword in line.lower() for keyword in ['error', 'failed', 'invalid', 'cannot']):
                        # 取这一行及后续几行作为错误信息
                        error_msg = '\n'.join(error_lines[i:i+5])
                        break
                
                # 如果没找到特定错误，取最后几行
                if not error_msg:
                    error_msg = '\n'.join(error_lines[-10:])
                
                # 如果还是空的，用完整的stderr（截取前500字符）
                if not error_msg:
                    error_msg = stderr[:500]
                
                return False, f"合成失败: {error_msg}"
                
        except Exception as e:
            import traceback
            error_detail = traceback.format_exc()
            return False, f"合成出错: {str(e)}\n详细信息: {error_detail[:500]}"


def main():
    st.title("🎬 视频合成工具")
    st.markdown("---")
    
    composer = VideoComposer()
    
    # 检查AI依赖
    ai_available, ai_error = composer.check_ai_dependencies()
    
    # 侧边栏 - 参数设置
    with st.sidebar:
        st.header("⚙️ 参数设置")
        
        # 人物缩放
        scale = st.slider("人物缩放比例", 0.3, 1.0, 1.0, 0.1)
        
        # 位置选择
        position = st.selectbox("人物位置", ["center", "bottom", "top"], index=1)
        
        # 背景音乐音量
        music_volume = st.slider("背景音乐音量", 0.0, 1.0, 0.1, 0.05,
                                help="背景音乐的音量大小（0.0=静音，1.0=原始音量）")
        
        # 抠像模式选择
        keying_mode = st.radio(
            "抠像模式",
            ["不使用抠像", "色度键抠像（超快，适合纯色背景）", "AI智能抠像（较慢，适合复杂背景）"],
            index=2 if ai_available else 0,
            help="选择抠像方式：色度键适合纯色背景（如绿幕），速度极快；AI抠像适合复杂背景，但速度较慢"
        )
        
        use_ai = False
        use_chromakey = False
        fast_mode = False
        process_scale = 1.0
        frame_skip = 1
        model_name = "silueta"  # 默认使用最快的模型
        chroma_color = "0x00FF00"  # 默认绿色
        chroma_similarity = 0.3
        chroma_blend = 0.1
        
        if keying_mode == "AI智能抠像（较慢，适合复杂背景）":
            if not ai_available:
                st.warning(f"⚠️ AI抠像不可用: {ai_error}")
                st.info("💡 安装命令: `pip install rembg opencv-python onnxruntime`")
                use_ai = False
            else:
                use_ai = True
                # AI抠像速度优化选项
                st.markdown("---")
                st.subheader("⚡ AI抠像速度优化")
                
                # 模型选择
                model_choice = st.selectbox(
                    "模型选择",
                    ["silueta（最快，精度较低）", "u2net（较快）", "u2net_human_seg（最慢，最精确）"],
                    index=0,
                    help="silueta最快但精度较低，u2net_human_seg最精确但最慢"
                )
                if "silueta" in model_choice:
                    model_name = "silueta"
                elif "u2net_human_seg" in model_choice:
                    model_name = "u2net_human_seg"
                else:
                    model_name = "u2net"
                
                fast_mode = st.checkbox("快速模式（降低分辨率处理）", value=True, 
                                       help="先缩小视频处理，再放大回原尺寸，速度提升3-5倍，质量略有下降")
                # 固定处理分辨率为1.0（原始分辨率）
                process_scale = 1.0
                
                frame_skip = st.selectbox("跳帧处理", [1, 2, 3, 4], index=0, format_func=lambda x: f"{x}（每{x}帧处理1帧）" if x > 1 else "1（处理所有帧）",
                                         help="跳帧可以减少处理时间，但可能导致动画不够流畅")
        elif keying_mode == "色度键抠像（超快，适合纯色背景）":
            use_chromakey = True
            st.markdown("---")
            st.subheader("⚡ 色度键设置")
            chroma_color_input = st.text_input("背景颜色（十六进制）", value="00FF00", 
                                               help="要去除的背景颜色，格式：RRGGBB（如：00FF00=绿色，0000FF=蓝色）")
            if chroma_color_input:
                try:
                    chroma_color = f"0x{chroma_color_input.upper()}"
                except:
                    chroma_color = "0x00FF00"
            chroma_similarity = st.slider("颜色相似度", 0.1, 1.0, 0.3, 0.05,
                                          help="越小越严格，只去除完全相同的颜色；越大去除范围越广")
            chroma_blend = st.slider("边缘混合", 0.0, 1.0, 0.1, 0.05,
                                    help="边缘混合程度，越小边缘越硬，越大边缘越柔和")
    
    # 主界面 - 文件上传
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📤 上传文件")
        
        # 支持多文件上传（串行处理）
        person_videos = st.file_uploader(
            "上传人物视频（可多选，将串行处理）",
            type=['mp4', 'mov', 'avi'],
            accept_multiple_files=True,
            help="可以同时上传多个人物视频，每个都会生成一个合成视频（按顺序逐个处理）"
        )
        if not person_videos:
            person_videos = []
        
        # 背景视频
        background_video = st.file_uploader(
            "上传背景视频（可选）",
            type=['mp4', 'mov', 'avi'],
            help="如果不上传，将使用默认背景视频"
        )
        
        # 背景音乐
        music_file = st.file_uploader(
            "上传背景音乐（可选）",
            type=['mp3', 'wav', 'm4a'],
            help="背景音乐文件"
        )
    
    with col2:
        st.subheader("📋 使用说明")
        st.markdown("""
        **串行处理模式** 🚀
        
        1. **上传人物视频**：可以同时选择多个视频文件（按顺序逐个处理）
        2. **上传背景视频**（可选）：所有视频共用同一个背景
        3. **上传背景音乐**（可选）：所有视频共用同一首音乐
        4. **设置参数**：在左侧调整人物大小和位置（应用于所有视频）
        5. **点击合成**：按顺序逐个处理所有视频
        
        **处理流程：**
        - 视频按顺序逐个处理（串行）
        - AI抠像（如果启用）
        - 视频合成
        - 添加背景音乐
        - 每个视频生成独立的合成结果
        
        **结果：**
        - 每个视频都有独立的下载按钮
        - 可以打包所有成功视频为ZIP下载
        
        **性能：**
        - 多个视频会按顺序逐个处理
        - 处理完一个视频后再处理下一个
        """)
    
    # 默认文件路径
    default_background = composer.workspace / "eda839de4cbad7dc1dae5ddf8282b6a8.mp4"
    default_music = composer.workspace / "古风仙音.mp3"
    
    # 合成按钮
    st.markdown("---")
    
    if st.button("🚀 开始合成", type="primary", use_container_width=True):
        if not person_videos or len(person_videos) == 0:
            st.error("❌ 请先上传人物视频！")
            return
        
        # 处理背景和音乐文件
        background_path = None
        if background_video:
            background_path = composer.temp_dir / f"background_{background_video.name}"
            with open(background_path, "wb") as f:
                f.write(background_video.getbuffer())
        else:
            # 使用默认背景
            if default_background.exists():
                background_path = default_background
            else:
                st.error("❌ 未找到默认背景视频，请上传背景视频")
                return
        
        music_path = None
        if music_file:
            music_path = composer.temp_dir / f"music_{music_file.name}"
            with open(music_path, "wb") as f:
                f.write(music_file.getbuffer())
        elif default_music.exists():
            music_path = default_music
        
        # 批量处理
        total_videos = len(person_videos)
        results = []
        
        # 创建总进度条
        total_progress = st.progress(0)
        total_status = st.empty()
        total_status.text(f"准备串行处理 {total_videos} 个视频...")
        
        # 为每个视频创建容器和状态（先创建所有容器）
        video_containers = []
        video_statuses = []
        video_progresses = []
        for idx, person_video in enumerate(person_videos):
            container = st.expander(f"📹 视频 {idx+1}/{total_videos}: {person_video.name}", expanded=True)
            with container:
                video_progress = st.progress(0)
                video_status = st.empty()
                video_progresses.append(video_progress)
                video_statuses.append(video_status)
            video_containers.append({
                'container': container,
                'idx': idx,
                'name': person_video.name
            })
        
        # 串行处理所有视频
        for idx, person_video in enumerate(person_videos):
            result = {
                'idx': idx,
                'name': person_video.name,
                'success': False,
                'output': None,
                'error': None,
                'status': '准备中...',
                'progress': 0.0
            }
            
            try:
                # 更新当前视频的状态
                video_statuses[idx].text(f"正在保存视频 {idx+1}...")
                video_progresses[idx].progress(0.05)
                total_status.text(f"正在处理视频 {idx+1}/{total_videos}: {person_video.name}")
                
                # 保存人物视频
                person_path = composer.temp_dir / f"person_{idx}_{person_video.name}"
                with open(person_path, "wb") as f:
                    f.write(person_video.getbuffer())
                
                video_statuses[idx].text(f"视频保存完成，开始处理...")
                video_progresses[idx].progress(0.1)
                
                # 抠像处理
                person_video_path = person_path
                if use_ai:
                    video_statuses[idx].text(f"正在使用AI进行智能抠像（视频 {idx+1}/{total_videos}）...")
                    video_progresses[idx].progress(0.2)
                    transparent_path = composer.temp_dir / f"person_{idx}_transparent.mov"
                    
                    # 定义进度回调函数，将AI抠像的进度映射到0.2-0.6范围
                    def ai_progress_callback(status, progress):
                        # progress是0.2-1.0（从ai_remove_background返回）
                        # 需要映射到0.2-0.6（在整个处理流程中的位置）
                        # 0.2 -> 0.2, 1.0 -> 0.6
                        mapped_progress = 0.2 + (progress - 0.2) * 0.5  # 0.2-0.6
                        video_progresses[idx].progress(mapped_progress)
                        video_statuses[idx].text(status)
                    
                    success, message = composer.ai_remove_background(
                        person_path, 
                        transparent_path,
                        progress_bar=video_progresses[idx],
                        status_text=video_statuses[idx],
                        fast_mode=fast_mode,
                        frame_skip=frame_skip,
                        process_scale=process_scale,
                        model_name=model_name,
                        progress_callback=ai_progress_callback
                    )
                    
                    if success:
                        person_video_path = transparent_path
                        video_statuses[idx].text(f"✅ AI抠像完成（视频 {idx+1}）")
                        video_progresses[idx].progress(0.6)
                    else:
                        video_statuses[idx].text(f"⚠️ AI抠像失败，使用原视频（视频 {idx+1}）")
                        video_progresses[idx].progress(0.6)
                        person_video_path = person_path
                elif use_chromakey:
                    video_statuses[idx].text(f"正在使用色度键抠像（视频 {idx+1}/{total_videos}）...")
                    video_progresses[idx].progress(0.2)
                    transparent_path = composer.temp_dir / f"person_{idx}_transparent.mov"
                    success, message = composer.chromakey_remove_background(
                        person_path,
                        transparent_path,
                        color=chroma_color,
                        similarity=chroma_similarity,
                        blend=chroma_blend,
                        progress_bar=video_progresses[idx],
                        status_text=video_statuses[idx]
                    )
                    
                    if success:
                        person_video_path = transparent_path
                        video_statuses[idx].text(f"✅ 色度键抠像完成（视频 {idx+1}）")
                        video_progresses[idx].progress(0.6)
                    else:
                        video_statuses[idx].text(f"⚠️ 色度键抠像失败，使用原视频（视频 {idx+1}）")
                        video_progresses[idx].progress(0.6)
                        person_video_path = person_path
                else:
                    video_statuses[idx].text(f"跳过抠像，直接合成...")
                    video_progresses[idx].progress(0.6)
                
                # 合成视频
                output_filename = f"output_{idx}_{Path(person_video.name).stem}.mp4"
                output_path = composer.temp_dir / output_filename
                
                video_statuses[idx].text(f"正在合成视频 {idx+1}/{total_videos}...")
                video_progresses[idx].progress(0.7)
                success, message = composer.compose_video(
                    person_video_path,
                    background_path,
                    music_path,
                    output_path,
                    scale=scale,
                    position=position,
                    music_volume=music_volume,
                    progress_bar=video_progresses[idx],
                    status_text=video_statuses[idx]
                )
                
                if success:
                    video_statuses[idx].text(f"✅ 视频 {idx+1} 合成完成！")
                    video_progresses[idx].progress(1.0)
                    result['progress'] = 1.0
                    result['status'] = f"✅ 视频 {idx+1} 合成完成！"
                    result['success'] = True
                    result['output'] = output_path
                else:
                    video_statuses[idx].text(f"❌ 视频 {idx+1} 合成失败: {message}")
                    video_progresses[idx].progress(0.9)
                    result['status'] = f"❌ 视频 {idx+1} 合成失败: {message}"
                    result['error'] = message
            
            except Exception as e:
                video_statuses[idx].text(f"❌ 处理出错: {str(e)}")
                video_progresses[idx].progress(0.0)
                result['status'] = f"❌ 处理出错: {str(e)}"
                result['error'] = str(e)
            
            results.append(result)
            
            # 更新总进度
            total_progress.progress((idx + 1) / total_videos)
            total_status.text(f"已完成 {idx + 1}/{total_videos} 个视频...")
            
            # 如果成功，显示下载按钮和预览
            if result['success']:
                with video_containers[idx]['container']:
                    output_path = result['output']
                    output_filename = f"output_{idx}_{Path(result['name']).stem}.mp4"
                    
                    col_download, col_preview = st.columns([1, 2])
                    with col_download:
                        with open(output_path, "rb") as f:
                            st.download_button(
                                label=f"📥 下载 {Path(result['name']).stem}",
                                data=f.read(),
                                file_name=output_filename,
                                mime="video/mp4",
                                key=f"download_{idx}"
                            )
                    with col_preview:
                        st.video(str(output_path))
        
        # 按原始顺序排序结果
        results.sort(key=lambda x: x['idx'])
        
        # 更新总进度和状态
        total_progress.progress(1.0)
        total_status.text(f"✅ 所有视频处理完成！")
        
        # 显示总体结果
        st.markdown("---")
        st.subheader("📊 处理结果汇总")
        
        success_count = sum(1 for r in results if r['success'])
        fail_count = total_videos - success_count
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("总视频数", total_videos)
        with col2:
            st.metric("成功", success_count, delta=None if success_count == 0 else f"{success_count}/{total_videos}")
        with col3:
            st.metric("失败", fail_count, delta=None if fail_count == 0 else f"{fail_count}/{total_videos}", delta_color="inverse")
        
        if success_count > 0:
            st.success(f"🎉 成功处理 {success_count} 个视频！")
        
        if fail_count > 0:
            st.error(f"❌ {fail_count} 个视频处理失败")
            for r in results:
                if not r['success']:
                    st.warning(f"  - {r['name']}: {r.get('error', '未知错误')}")
        
        # 批量下载（如果有多个成功）
        if success_count > 1:
            st.markdown("---")
            st.subheader("📦 批量下载")
            
            # 创建zip文件
            import zipfile
            zip_path = composer.temp_dir / "all_outputs.zip"
            
            if st.button("📦 打包所有成功视频为ZIP", use_container_width=True):
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for r in results:
                        if r['success'] and r['output'] and r['output'].exists():
                            zipf.write(r['output'], Path(r['output']).name)
                
                with open(zip_path, "rb") as f:
                    st.download_button(
                        label="📥 下载所有视频（ZIP格式）",
                        data=f.read(),
                        file_name="所有合成视频.zip",
                        mime="application/zip",
                        use_container_width=True
                    )


if __name__ == "__main__":
    main()

