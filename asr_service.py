"""
讯飞ASR实时语音识别服务
支持WebSocket流式识别
"""

import asyncio
import websockets
import json
import base64
import hashlib
import hmac
import time
from datetime import datetime
from urllib.parse import urlencode, quote
from config import XUNFEI_APPID, XUNFEI_API_KEY, XUNFEI_API_SECRET, ASR_SAMPLE_RATE


class XunfeiASR:
    """讯飞语音识别客户端"""

    def __init__(self):
        self.appid = XUNFEI_APPID
        self.api_key = XUNFEI_API_KEY
        self.api_secret = XUNFEI_API_SECRET
        self.host = "iat-api.xfyun.cn"
        self.path = "/v2/iat"
        self.url = f"wss://{self.host}{self.path}"

    def _generate_auth_url(self):
        """生成讯飞WebSocket鉴权URL"""
        date = datetime.utcnow().strftime('%a, %d %b %Y %H:%M:%S GMT')

        # 构建签名原文
        signature_origin = f"host: {self.host}\n"
        signature_origin += f"date: {date}\n"
        signature_origin += f"GET {self.path} HTTP/1.1"

        # 使用HMAC-SHA256进行签名
        signature_sha = hmac.new(
            self.api_secret.encode('utf-8'),
            signature_origin.encode('utf-8'),
            digestmod=hashlib.sha256
        ).digest()
        signature_sha = base64.b64encode(signature_sha).decode('utf-8')

        # 构建authorization
        authorization_origin = f'api_key="{self.api_key}", algorithm="hmac-sha256", '
        authorization_origin += f'headers="host date request-line", signature="{signature_sha}"'
        authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode('utf-8')

        # 构建最终URL
        params = {
            "authorization": authorization,
            "date": date,
            "host": self.host
        }

        return self.url + "?" + urlencode(params)

    def _create_request_params(self):
        """创建识别请求参数"""
        return {
            "common": {
                "app_id": self.appid
            },
            "business": {
                "language": "zh_cn",
                "domain": "iat",
                "accent": "mandarin",
                "vad_eos": 3000,  # 静音检测3秒
                "dwa": "wpgs",    # 动态修正
                "pd": "tech"      # 技术领域优化
            },
            "data": {
                "status": 0,
                "format": "audio/L16;rate=16000",
                "encoding": "raw",
                "audio": ""
            }
        }

    async def recognize_stream(self, audio_queue, text_callback):
        """
        流式语音识别

        Args:
            audio_queue: asyncio.Queue 音频数据队列
            text_callback: 回调函数，接收识别到的文本
        """
        ws_url = self._generate_auth_url()

        try:
            async with websockets.connect(ws_url) as ws:
                # 发送第一帧
                params = self._create_request_params()
                await ws.send(json.dumps(params))

                frame_size = 1280  # 每帧音频大小
                status = 1  # 1: 中间帧, 2: 最后一帧

                while True:
                    try:
                        # 从队列获取音频数据
                        audio_data = await asyncio.wait_for(
                            audio_queue.get(),
                            timeout=5.0
                        )

                        if audio_data is None:  # 结束信号
                            status = 2

                        # 发送音频帧
                        if audio_data:
                            audio_base64 = base64.b64encode(audio_data).decode('utf-8')
                            params["data"]["audio"] = audio_base64
                            params["data"]["status"] = status
                            await ws.send(json.dumps(params))

                        if status == 2:
                            break

                        # 接收识别结果
                        try:
                            response = await asyncio.wait_for(
                                ws.recv(),
                                timeout=0.1
                            )
                            result = json.loads(response)

                            if result.get("code") != 0:
                                print(f"ASR错误: {result.get('message')}")
                                continue

                            # 解析识别结果
                            data = result.get("data", {})
                            if "result" in data:
                                ws_result = data["result"].get("ws", [])
                                text = ""
                                for item in ws_result:
                                    cw = item.get("cw", [])
                                    for word in cw:
                                        text += word.get("w", "")

                                if text:
                                    # 判断是否是最终结果
                                    is_final = data["result"].get("ls", False)
                                    await text_callback(text, is_final)

                        except asyncio.TimeoutError:
                            pass

                    except asyncio.TimeoutError:
                        continue

        except Exception as e:
            print(f"ASR连接错误: {e}")
            raise


class AudioCollector:
    """音频数据收集器"""

    def __init__(self):
        self.audio_queue = asyncio.Queue()
        self.is_recording = False

    async def add_audio(self, audio_data: bytes):
        """添加音频数据到队列"""
        await self.audio_queue.put(audio_data)

    async def stop(self):
        """停止录音"""
        await self.audio_queue.put(None)

    def get_queue(self):
        """获取音频队列"""
        return self.audio_queue


class TextAccumulator:
    """文本累积器 - 处理实时识别结果"""

    def __init__(self, sentence_callback):
        self.current_text = ""
        self.sentence_callback = sentence_callback
        self.last_update_time = time.time()
        self.sentence_end_marks = [".", "?", "!", "。", "？", "！", ";", "；"]

    async def add_text(self, text: str, is_final: bool = False):
        """添加识别文本"""
        self.current_text += text
        self.last_update_time = time.time()

        # 检查是否构成完整句子
        if is_final or self._is_sentence_end(self.current_text):
            if self.current_text.strip():
                await self.sentence_callback(self.current_text.strip())
                self.current_text = ""

    def _is_sentence_end(self, text: str) -> bool:
        """检查文本是否以句子结束符结尾"""
        if not text:
            return False
        return any(text.strip().endswith(mark) for mark in self.sentence_end_marks)

    async def check_timeout(self, timeout_seconds: float = 3.0):
        """检查静音超时，强制提交当前文本"""
        while True:
            await asyncio.sleep(0.5)
            if self.current_text and (time.time() - self.last_update_time) > timeout_seconds:
                await self.sentence_callback(self.current_text.strip())
                self.current_text = ""


# 测试代码
if __name__ == "__main__":
    async def test_callback(text, is_final):
        print(f"识别结果: {text} (final={is_final})")

    async def sentence_handler(sentence):
        print(f"完整句子: {sentence}")

    async def main():
        # 创建测试音频数据
        collector = AudioCollector()
        accumulator = TextAccumulator(sentence_handler)

        asr = XunfeiASR()

        # 模拟音频输入
        test_audio = b'\x00' * 1280

        async def mock_audio_input():
            for i in range(10):
                await collector.add_audio(test_audio)
                await asyncio.sleep(0.04)
            await collector.stop()

        # 运行测试
        await asyncio.gather(
            mock_audio_input(),
            asr.recognize_stream(collector.get_queue(), test_callback)
        )

    asyncio.run(main())
