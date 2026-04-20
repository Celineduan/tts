"""
芯片战略岗面试助手 - 主程序
整合ASR语音识别、Claude AI回答和Web界面
"""

import asyncio
import json
import logging
import base64
import numpy as np
from typing import Set
from datetime import datetime

from aiohttp import web
import aiohttp

from config import HOST, PORT
from asr_service import XunfeiASR, TextAccumulator
from llm_service import InterviewAssistant
from audio_capture import AudioProcessor, AudioConfig

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class InterviewServer:
    """面试助手服务器"""

    def __init__(self):
        self.app = web.Application()
        self.websockets: Set[web.WebSocketResponse] = set()
        self.assistant = InterviewAssistant()
        self.audio_processor = AudioProcessor()
        self.asr = XunfeiASR()

        # 当前会话状态
        self.current_question = ""
        self.is_processing = False
        self.audio_queue = asyncio.Queue()

        # 设置路由
        self._setup_routes()

    def _setup_routes(self):
        """设置HTTP路由"""
        self.app.router.add_get('/', self.index_handler)
        self.app.router.add_get('/ws', self.websocket_handler)
        self.app.router.add_static('/static/', path='static', name='static')

    async def index_handler(self, request):
        """主页处理器"""
        return web.FileResponse('templates/index.html')

    async def websocket_handler(self, request):
        """WebSocket处理器"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.websockets.add(ws)

        logger.info(f"WebSocket客户端已连接: {request.remote}")

        try:
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.BINARY:
                    # 接收音频数据
                    await self._handle_audio_data(msg.data, ws)

                elif msg.type == aiohttp.WSMsgType.TEXT:
                    # 接收文本命令
                    await self._handle_text_command(msg.data, ws)

                elif msg.type == aiohttp.WSMsgType.ERROR:
                    logger.error(f"WebSocket错误: {ws.exception()}")

        finally:
            self.websockets.discard(ws)
            logger.info(f"WebSocket客户端已断开: {request.remote}")

        return ws

    async def _handle_audio_data(self, audio_data: bytes, ws: web.WebSocketResponse):
        """处理音频数据"""
        try:
            # 将音频数据放入队列
            await self.audio_queue.put(audio_data)

            # 计算音量并发送给客户端
            volume = self._calculate_volume(audio_data)
            await ws.send_json({
                'type': 'volume',
                'level': min(1.0, volume / 5000)
            })

        except Exception as e:
            logger.error(f"处理音频数据错误: {e}")

    async def _handle_text_command(self, data: str, ws: web.WebSocketResponse):
        """处理文本命令"""
        try:
            command = json.loads(data)
            cmd_type = command.get('type')

            if cmd_type == 'start_recording':
                await self._start_recording(ws)
            elif cmd_type == 'stop_recording':
                await self._stop_recording(ws)
            elif cmd_type == 'clear_history':
                self.assistant.clear_history()
                await ws.send_json({
                    'type': 'success',
                    'message': '历史记录已清空'
                })

        except json.JSONDecodeError:
            logger.warning(f"无效的JSON命令: {data}")
        except Exception as e:
            logger.error(f"处理命令错误: {e}")

    async def _start_recording(self, ws: web.WebSocketResponse):
        """开始录音"""
        if self.is_processing:
            return

        self.is_processing = True
        self.current_question = ""

        # 启动ASR处理任务
        asyncio.create_task(self._asr_processing_loop(ws))

        await ws.send_json({
            'type': 'status',
            'recording': True
        })

        logger.info("开始录音和识别")

    async def _stop_recording(self, ws: web.WebSocketResponse):
        """停止录音"""
        self.is_processing = False
        await self.audio_queue.put(None)  # 发送结束信号

        await ws.send_json({
            'type': 'status',
            'recording': False
        })

        logger.info("停止录音")

    async def _asr_processing_loop(self, ws: web.WebSocketResponse):
        """ASR处理循环"""
        try:
            # 创建文本累积器
            async def on_sentence(text: str):
                """句子完成回调"""
                if text.strip():
                    self.current_question = text
                    await ws.send_json({
                        'type': 'transcription',
                        'text': text,
                        'is_partial': False
                    })

                    # 触发AI回答
                    await self._generate_answer(text, ws)

            accumulator = TextAccumulator(on_sentence)

            # 启动超时检查任务
            timeout_task = asyncio.create_task(
                accumulator.check_timeout(timeout_seconds=3.0)
            )

            # 启动ASR识别
            async def asr_callback(text: str, is_final: bool):
                """ASR识别回调"""
                await accumulator.add_text(text, is_final)
                await ws.send_json({
                    'type': 'transcription',
                    'text': accumulator.current_text,
                    'is_partial': True
                })

            await self.asr.recognize_stream(self.audio_queue, asr_callback)

            # 取消超时检查
            timeout_task.cancel()

        except Exception as e:
            logger.error(f"ASR处理错误: {e}")
            await ws.send_json({
                'type': 'error',
                'message': f'语音识别出错: {str(e)}'
            })

    async def _generate_answer(self, question: str, ws: web.WebSocketResponse):
        """生成AI回答"""
        try:
            # 发送开始信号
            await ws.send_json({'type': 'answer_start'})

            full_answer = ""

            # 流式获取回答
            async for chunk in self.assistant.process_question_stream(question):
                full_answer += chunk
                await ws.send_json({
                    'type': 'answer_chunk',
                    'text': chunk
                })

            # 发送结束信号
            await ws.send_json({
                'type': 'answer_end',
                'question': question,
                'answer': full_answer
            })

            logger.info(f"已生成回答，长度: {len(full_answer)}")

        except Exception as e:
            logger.error(f"生成回答错误: {e}")
            await ws.send_json({
                'type': 'error',
                'message': f'生成回答出错: {str(e)}'
            })

    def _calculate_volume(self, audio_data: bytes) -> float:
        """计算音频音量"""
        try:
            audio_array = np.frombuffer(audio_data, dtype=np.int16)
            return float(np.abs(audio_array).mean())
        except:
            return 0.0

    async def run(self):
        """运行服务器"""
        runner = web.AppRunner(self.app)
        await runner.setup()

        site = web.TCPSite(runner, HOST, PORT)
        await site.start()

        logger.info(f"服务器已启动: http://{HOST}:{PORT}")
        logger.info("请在浏览器中打开上述地址使用面试助手")

        # 保持运行
        while True:
            await asyncio.sleep(3600)


# 简化版：文本输入模式（无需讯飞ASR）
class TextInterviewServer:
    """文本输入版面试助手（无需API密钥即可测试）"""

    def __init__(self):
        self.app = web.Application()
        self.assistant = InterviewAssistant()

        self._setup_routes()

    def _setup_routes(self):
        self.app.router.add_get('/', self.index_handler)
        self.app.router.add_get('/ws', self.websocket_handler)
        self.app.router.add_post('/api/ask', self.ask_handler)
        self.app.router.add_static('/static/', path='static', name='static')

    async def index_handler(self, request):
        return web.FileResponse('templates/index.html')

    async def ask_handler(self, request):
        """HTTP API: 提问"""
        try:
            data = await request.json()
            question = data.get('question', '')

            if not question:
                return web.json_response(
                    {'error': '问题不能为空'},
                    status=400
                )

            answer = await self.assistant.process_question(question)

            return web.json_response({
                'question': question,
                'answer': answer,
                'timestamp': datetime.now().isoformat()
            })

        except Exception as e:
            return web.json_response(
                {'error': str(e)},
                status=500
            )

    async def websocket_handler(self, request):
        """WebSocket处理器 - 支持文本输入和流式输出"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        logger.info(f"WebSocket客户端已连接")

        try:
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    data = json.loads(msg.data)

                    if data.get('type') == 'question':
                        question = data.get('text', '')

                        # 发送确认
                        await ws.send_json({
                            'type': 'transcription',
                            'text': question,
                            'is_partial': False
                        })

                        # 生成回答
                        await ws.send_json({'type': 'answer_start'})

                        full_answer = ""
                        async for chunk in self.assistant.process_question_stream(question):
                            full_answer += chunk
                            await ws.send_json({
                                'type': 'answer_chunk',
                                'text': chunk
                            })

                        await ws.send_json({
                            'type': 'answer_end',
                            'question': question,
                            'answer': full_answer
                        })

                elif msg.type == aiohttp.WSMsgType.ERROR:
                    logger.error(f"WebSocket错误: {ws.exception()}")

        except json.JSONDecodeError:
            pass
        except Exception as e:
            logger.error(f"WebSocket处理错误: {e}")
        finally:
            logger.info("WebSocket客户端已断开")

        return ws

    async def run(self):
        runner = web.AppRunner(self.app)
        await runner.setup()

        site = web.TCPSite(runner, HOST, PORT)
        await site.start()

        logger.info(f"文本版服务器已启动: http://{HOST}:{PORT}")

        while True:
            await asyncio.sleep(3600)


# 测试模式
async def test_mode():
    """测试模式 - 命令行交互"""
    print("=" * 60)
    print("芯片战略岗面试助手 - 测试模式")
    print("=" * 60)
    print()

    assistant = InterviewAssistant()

    test_questions = [
        "请分析一下当前AI芯片市场的竞争格局",
        "如何评估一家芯片设计公司的投资价值？",
        "RISC-V架构对中国芯片产业有什么意义？",
        "Chiplet技术会如何改变半导体行业？"
    ]

    print("测试问题列表:")
    for i, q in enumerate(test_questions, 1):
        print(f"{i}. {q}")
    print()

    while True:
        print("\n选项:")
        print("1-4: 选择测试问题")
        print("0: 自定义问题")
        print("q: 退出")

        choice = input("\n请选择: ").strip()

        if choice == 'q':
            break
        elif choice in '1234':
            question = test_questions[int(choice) - 1]
        elif choice == '0':
            question = input("请输入问题: ").strip()
        else:
            print("无效选择")
            continue

        if not question:
            continue

        print(f"\n问题: {question}")
        print("-" * 60)
        print("回答: ", end="", flush=True)

        async for chunk in assistant.process_question_stream(question):
            print(chunk, end="", flush=True)

        print("\n" + "=" * 60)


def main():
    """主入口"""
    import sys

    print("""
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║           芯片战略岗面试助手                             ║
║           Chip Strategy Interview Assistant              ║
║                                                          ║
║  功能: 实时语音识别 + AI智能回答                         ║
║  适用: 小米集团战略投资岗位面试                          ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
    """)

    if len(sys.argv) > 1:
        if sys.argv[1] == 'test':
            # 测试模式
            asyncio.run(test_mode())
        elif sys.argv[1] == 'text':
            # 文本版服务器（无需讯飞ASR）
            server = TextInterviewServer()
            asyncio.run(server.run())
        else:
            print(f"未知参数: {sys.argv[1]}")
            print("用法: python main.py [test|text]")
    else:
        # 完整版服务器（需要讯飞ASR）
        print("启动完整版服务器（需要讯飞ASR API密钥）...")
        print("如需测试模式，请运行: python main.py test")
        print("如需文本版，请运行: python main.py text")
        print()

        server = InterviewServer()
        asyncio.run(server.run())


if __name__ == "__main__":
    main()
