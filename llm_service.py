"""
Claude API服务
处理面试问题的智能回答
"""

import asyncio
import aiohttp
import json
from typing import AsyncGenerator, Optional
from config import CLAUDE_API_KEY, CLAUDE_MODEL, CLAUDE_MAX_TOKENS, SYSTEM_PROMPT


class ClaudeService:
    """Claude API客户端"""

    def __init__(self):
        self.api_key = CLAUDE_API_KEY
        self.model = CLAUDE_MODEL
        self.max_tokens = CLAUDE_MAX_TOKENS
        self.system_prompt = SYSTEM_PROMPT
        self.api_url = "https://api.anthropic.com/v1/messages"
        self.headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

    async def ask(self, question: str, stream: bool = False) -> str:
        """
        向Claude提问

        Args:
            question: 面试问题
            stream: 是否使用流式输出

        Returns:
            Claude的回答
        """
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self.system_prompt,
            "messages": [
                {"role": "user", "content": question}
            ],
            "stream": stream
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise Exception(f"API错误 {response.status}: {error_text}")

                    if stream:
                        return await self._handle_stream(response)
                    else:
                        result = await response.json()
                        return self._extract_content(result)

        except asyncio.TimeoutError:
            return "请求超时，请稍后重试"
        except Exception as e:
            return f"调用Claude API时出错: {str(e)}"

    async def ask_stream(self, question: str) -> AsyncGenerator[str, None]:
        """
        流式获取Claude回答

        Args:
            question: 面试问题

        Yields:
            回答的文本片段
        """
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self.system_prompt,
            "messages": [
                {"role": "user", "content": question}
            ],
            "stream": True
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        yield f"API错误: {error_text}"
                        return

                    async for line in response.content:
                        line = line.decode('utf-8').strip()
                        if line.startswith('data: '):
                            data = line[6:]
                            if data == '[DONE]':
                                break
                            try:
                                event = json.loads(data)
                                if event.get('type') == 'content_block_delta':
                                    delta = event.get('delta', {})
                                    if 'text' in delta:
                                        yield delta['text']
                            except json.JSONDecodeError:
                                continue

        except Exception as e:
            yield f"流式请求出错: {str(e)}"

    def _extract_content(self, result: dict) -> str:
        """从API响应中提取内容"""
        content = result.get("content", [])
        if content and len(content) > 0:
            return content[0].get("text", "")
        return "未获取到回答内容"

    async def _handle_stream(self, response) -> str:
        """处理流式响应"""
        full_text = ""
        async for line in response.content:
            line = line.decode('utf-8').strip()
            if line.startswith('data: '):
                data = line[6:]
                if data == '[DONE]':
                    break
                try:
                    event = json.loads(data)
                    if event.get('type') == 'content_block_delta':
                        delta = event.get('delta', {})
                        if 'text' in delta:
                            full_text += delta['text']
                except json.JSONDecodeError:
                    continue
        return full_text


class InterviewAssistant:
    """面试助手 - 整合ASR和LLM"""

    def __init__(self):
        self.claude = ClaudeService()
        self.conversation_history = []
        self.is_processing = False

    async def process_question(self, question: str) -> str:
        """
        处理面试问题并返回答案

        Args:
            question: 识别到的问题文本

        Returns:
            结构化回答
        """
        if not question or len(question.strip()) < 5:
            return "问题太短，请重新提问"

        self.is_processing = True
        try:
            # 添加对话历史上下文
            context = self._build_context()
            full_question = context + question if context else question

            answer = await self.claude.ask(full_question)

            # 保存对话历史
            self.conversation_history.append({
                "question": question,
                "answer": answer
            })

            # 限制历史记录长度
            if len(self.conversation_history) > 5:
                self.conversation_history = self.conversation_history[-5:]

            return answer

        finally:
            self.is_processing = False

    async def process_question_stream(self, question: str) -> AsyncGenerator[str, None]:
        """
        流式处理面试问题

        Args:
            question: 识别到的问题文本

        Yields:
            回答的文本片段
        """
        if not question or len(question.strip()) < 5:
            yield "问题太短，请重新提问"
            return

        self.is_processing = True
        full_answer = ""

        try:
            context = self._build_context()
            full_question = context + question if context else question

            async for chunk in self.claude.ask_stream(full_question):
                full_answer += chunk
                yield chunk

            # 保存完整对话
            self.conversation_history.append({
                "question": question,
                "answer": full_answer
            })

            if len(self.conversation_history) > 5:
                self.conversation_history = self.conversation_history[-5:]

        finally:
            self.is_processing = False

    def _build_context(self) -> str:
        """构建对话上下文"""
        if not self.conversation_history:
            return ""

        context = "之前的对话:\n"
        for item in self.conversation_history[-3:]:  # 最近3轮
            context += f"Q: {item['question']}\n"
            context += f"A: {item['answer'][:100]}...\n\n"
        context += "现在的问题是:\n"
        return context

    def clear_history(self):
        """清除对话历史"""
        self.conversation_history = []


# 测试代码
if __name__ == "__main__":
    async def test():
        assistant = InterviewAssistant()

        # 测试问题
        test_questions = [
            "请分析一下当前AI芯片市场的竞争格局",
            "如何评估一家芯片设计公司的投资价值？"
        ]

        for question in test_questions:
            print(f"\n问题: {question}")
            print("回答: ", end="", flush=True)

            async for chunk in assistant.process_question_stream(question):
                print(chunk, end="", flush=True)
            print()

    asyncio.run(test())
