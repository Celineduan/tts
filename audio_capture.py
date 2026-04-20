"""
音频采集模块
支持麦克风实时录音和WebRTC音频流
"""

import asyncio
import numpy as np
from typing import Optional, Callable
from dataclasses import dataclass
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class AudioConfig:
    """音频配置"""
    sample_rate: int = 16000  # 讯飞ASR要求16kHz
    channels: int = 1         # 单声道
    chunk_size: int = 1280    # 每帧大小（40ms @ 16kHz）
    format_bits: int = 16     # 16位采样


class AudioCapture:
    """音频采集器基类"""

    def __init__(self, config: AudioConfig = None):
        self.config = config or AudioConfig()
        self.is_recording = False
        self.audio_callback: Optional[Callable[[bytes], None]] = None

    async def start(self):
        """开始录音"""
        raise NotImplementedError

    async def stop(self):
        """停止录音"""
        raise NotImplementedError

    def set_callback(self, callback: Callable[[bytes], None]):
        """设置音频数据回调"""
        self.audio_callback = callback


class PyAudioCapture(AudioCapture):
    """基于PyAudio的本地麦克风采集"""

    def __init__(self, config: AudioConfig = None):
        super().__init__(config)
        self.audio = None
        self.stream = None

    async def start(self):
        """开始录音"""
        try:
            import pyaudio

            self.audio = pyaudio.PyAudio()

            self.stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=self.config.channels,
                rate=self.config.sample_rate,
                input=True,
                frames_per_buffer=self.config.chunk_size,
                stream_callback=self._callback
            )

            self.is_recording = True
            self.stream.start_stream()
            logger.info("麦克风录音已启动")

            # 保持录音状态
            while self.is_recording:
                await asyncio.sleep(0.1)

        except ImportError:
            logger.error("请安装PyAudio: pip install pyaudio")
            raise
        except Exception as e:
            logger.error(f"启动录音失败: {e}")
            raise

    def _callback(self, in_data, frame_count, time_info, status):
        """PyAudio回调函数"""
        if self.audio_callback and self.is_recording:
            asyncio.create_task(self._async_callback(in_data))
        return (in_data, pyaudio.paContinue)

    async def _async_callback(self, data: bytes):
        """异步回调包装"""
        if self.audio_callback:
            self.audio_callback(data)

    async def stop(self):
        """停止录音"""
        self.is_recording = False

        if self.stream:
            self.stream.stop_stream()
            self.stream.close()

        if self.audio:
            self.audio.terminate()

        logger.info("麦克风录音已停止")


class WebRTCAudioCapture(AudioCapture):
    """WebRTC浏览器音频采集（用于Web界面）"""

    def __init__(self, config: AudioConfig = None):
        super().__init__(config)
        self.audio_queue = asyncio.Queue()

    async def start(self):
        """WebRTC不需要本地启动，由浏览器处理"""
        self.is_recording = True
        logger.info("WebRTC音频采集已就绪，等待浏览器连接")

    async def stop(self):
        """停止WebRTC采集"""
        self.is_recording = False
        logger.info("WebRTC音频采集已停止")

    async def receive_audio(self, audio_data: bytes):
        """接收来自浏览器的音频数据"""
        if self.is_recording and self.audio_callback:
            self.audio_callback(audio_data)
        await self.audio_queue.put(audio_data)

    async def get_audio(self) -> bytes:
        """获取音频数据"""
        return await self.audio_queue.get()


class SilenceDetector:
    """静音检测器 - 用于自动断句"""

    def __init__(
        self,
        sample_rate: int = 16000,
        silence_threshold: int = 500,  # 静音阈值
        silence_duration: float = 2.0,  # 静音持续时间（秒）
        min_speech_duration: float = 0.5  # 最小语音时长
    ):
        self.sample_rate = sample_rate
        self.silence_threshold = silence_threshold
        self.silence_duration = silence_duration
        self.min_speech_duration = min_speech_duration

        self.silence_frames = 0
        self.silence_limit = int(silence_duration * sample_rate / 1280)
        self.is_speaking = False
        self.speech_start_time = None

    def process(self, audio_data: bytes) -> dict:
        """
        处理音频帧，检测语音状态

        Returns:
            {
                'is_speaking': bool,
                'is_sentence_end': bool,
                'volume': float
            }
        """
        # 转换为numpy数组计算音量
        audio_array = np.frombuffer(audio_data, dtype=np.int16)
        volume = np.abs(audio_array).mean()

        result = {
            'is_speaking': False,
            'is_sentence_end': False,
            'volume': volume
        }

        # 检测是否有语音
        if volume > self.silence_threshold:
            if not self.is_speaking:
                self.is_speaking = True
                self.speech_start_time = asyncio.get_event_loop().time()
            self.silence_frames = 0
            result['is_speaking'] = True
        else:
            if self.is_speaking:
                self.silence_frames += 1
                if self.silence_frames >= self.silence_limit:
                    # 静音超过阈值，认为句子结束
                    result['is_sentence_end'] = True
                    self.is_speaking = False
                    self.silence_frames = 0

        return result

    def reset(self):
        """重置检测器状态"""
        self.silence_frames = 0
        self.is_speaking = False
        self.speech_start_time = None


class AudioProcessor:
    """音频处理器 - 整合采集、检测和分发"""

    def __init__(self):
        self.config = AudioConfig()
        self.capture: Optional[AudioCapture] = None
        self.silence_detector = SilenceDetector()
        self.audio_buffer = bytearray()
        self.on_sentence: Optional[Callable[[bytes], None]] = None
        self.on_volume: Optional[Callable[[float], None]] = None

    def setup_microphone(self):
        """设置麦克风采集"""
        self.capture = PyAudioCapture(self.config)
        self.capture.set_callback(self._on_audio)

    def setup_webrtc(self):
        """设置WebRTC采集"""
        self.capture = WebRTCAudioCapture(self.config)
        self.capture.set_callback(self._on_audio)

    def _on_audio(self, audio_data: bytes):
        """音频数据回调"""
        # 添加到缓冲区
        self.audio_buffer.extend(audio_data)

        # 静音检测
        result = self.silence_detector.process(audio_data)

        # 音量回调
        if self.on_volume:
            self.on_volume(result['volume'])

        # 句子结束检测
        if result['is_sentence_end'] and len(self.audio_buffer) > 0:
            if self.on_sentence:
                self.on_sentence(bytes(self.audio_buffer))
            self.audio_buffer.clear()

    async def start(self):
        """启动音频处理"""
        if self.capture:
            await self.capture.start()

    async def stop(self):
        """停止音频处理"""
        if self.capture:
            await self.capture.stop()

    def get_buffered_audio(self) -> bytes:
        """获取当前缓冲的音频"""
        return bytes(self.audio_buffer)

    def clear_buffer(self):
        """清空缓冲区"""
        self.audio_buffer.clear()
        self.silence_detector.reset()


# 模拟音频生成器（用于测试）
class MockAudioGenerator:
    """模拟音频生成器"""

    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
        self.chunk_size = 1280

    async def generate_silence(self, duration: float):
        """生成静音"""
        num_chunks = int(duration * self.sample_rate / self.chunk_size)
        for _ in range(num_chunks):
            yield b'\x00' * self.chunk_size
            await asyncio.sleep(self.chunk_size / self.sample_rate)

    async def generate_tone(self, frequency: float, duration: float):
        """生成正弦波"""
        import math

        num_samples = int(duration * self.sample_rate)
        samples = []

        for i in range(num_samples):
            sample = int(32767 * 0.5 * math.sin(2 * math.pi * frequency * i / self.sample_rate))
            samples.append(sample)

        # 转换为字节
        audio_data = np.array(samples, dtype=np.int16).tobytes()

        # 分块输出
        for i in range(0, len(audio_data), self.chunk_size):
            chunk = audio_data[i:i + self.chunk_size]
            if len(chunk) < self.chunk_size:
                chunk += b'\x00' * (self.chunk_size - len(chunk))
            yield chunk
            await asyncio.sleep(self.chunk_size / self.sample_rate)


# 测试代码
if __name__ == "__main__":
    async def test():
        # 测试静音检测
        detector = SilenceDetector()

        # 生成测试音频
        generator = MockAudioGenerator()

        print("测试静音检测...")
        async for chunk in generator.generate_tone(440, 1.0):
            result = detector.process(chunk)
            print(f"音量: {result['volume']:.0f}, 说话中: {result['is_speaking']}")

        print("\n测试静音...")
        async for chunk in generator.generate_silence(3.0):
            result = detector.process(chunk)
            if result['is_sentence_end']:
                print("检测到句子结束!")

    asyncio.run(test())
