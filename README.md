# 芯片战略岗面试助手

专为小米集团战略投资岗位设计的AI面试助手，实现实时语音识别 + 智能回答输出。

## 功能特性

- **实时语音识别**: 基于讯飞ASR，支持流式识别面试官语音
- **AI智能回答**: 基于Claude 3.5 Sonnet，针对芯片/半导体领域优化
- **Web实时界面**: 现代化UI，支持音量可视化、流式输出
- **专业领域知识**: 覆盖半导体产业链、投资估值、竞争格局分析

## 技术架构

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   麦克风输入     │────▶│   讯飞ASR       │────▶│   文本累积器     │
│  (WebRTC/本地)   │     │  (WebSocket)    │     │  (断句检测)      │
└─────────────────┘     └─────────────────┘     └────────┬────────┘
                                                         │
                              ┌──────────────────────────┘
                              ▼
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Web前端界面    │◀────│   流式输出      │◀────│   Claude API    │
│  (实时显示)      │     │  (WebSocket)    │     │  (面试助手Prompt)│
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置API密钥

编辑 `config.py` 文件，填入你的API密钥：

```python
# 讯飞开放平台 (https://www.xfyun.cn/)
XUNFEI_APPID = "your_appid"
XUNFEI_API_KEY = "your_api_key"
XUNFEI_API_SECRET = "your_api_secret"

# Claude API (https://console.anthropic.com/)
CLAUDE_API_KEY = "your_claude_api_key"
```

### 3. 运行服务

#### 模式一：完整版（语音输入）
```bash
python main.py
```

#### 模式二：文本版（无需讯飞API）
```bash
python main.py text
```

#### 模式三：命令行测试
```bash
python main.py test
```

### 4. 使用

打开浏览器访问 `http://localhost:8080`

1. 点击"开始录音"按钮
2. 对着麦克风说话（面试官提问）
3. 系统自动识别问题并生成AI回答
4. 回答以流式方式实时显示

## 系统要求

- Python 3.8+
- 麦克风设备
- 网络连接（API调用）

## 项目结构

```
chip_interview_assistant/
├── main.py              # 主程序入口
├── config.py            # 配置文件
├── asr_service.py       # 讯飞ASR服务
├── llm_service.py       # Claude API服务
├── audio_capture.py     # 音频采集模块
├── requirements.txt     # 依赖包
├── templates/
│   └── index.html       # Web界面
├── static/              # 静态资源
└── README.md            # 说明文档
```

## 核心功能说明

### 1. 语音识别流程

```python
# 音频采集 → 讯飞ASR → 文本累积 → 断句检测
async for text in xunfei_asr_stream():
    accumulated_text += text
    if is_sentence_end(accumulated_text):
        trigger_claude(accumulated_text)
```

### 2. AI回答生成

```python
# 流式获取Claude回答
async for chunk in claude.ask_stream(question):
    yield chunk  # 实时推送到前端
```

### 3. 断句检测策略

- **标点符号检测**: 检测句号、问号、感叹号
- **静音超时**: 3秒静音自动断句
- **语义完整性**: 基于讯飞ASR的句子结束标记

## 面试场景优化

### 专业领域知识

系统Prompt针对以下领域进行了优化：

1. **半导体产业链**
   - 设计：EDA工具、IP核、芯片架构
   - 制造：晶圆厂、制程技术、良率
   - 封测：先进封装、测试设备
   - 设备材料：光刻机、刻蚀设备、大硅片

2. **市场趋势分析**
   - AI芯片：GPU、TPU、NPU竞争格局
   - 汽车芯片：MCU、功率半导体、传感器
   - IoT芯片：低功耗设计、RISC-V生态
   - 存储芯片：DRAM、NAND Flash周期

3. **投资估值方法**
   - DCF模型、可比公司法
   - VC/PE估值倍数
   - 技术壁垒评估
   - 市场份额分析

4. **竞争格局**
   - 高通、联发科、英伟达、AMD
   - 中国芯片企业：海思、寒武纪、地平线
   - 地缘政治与供应链风险

## 部署建议

### 本地部署

```bash
# 安装依赖
pip install -r requirements.txt

# 运行服务
python main.py
```

### 生产环境

```bash
# 使用Gunicorn (Linux/Mac)
gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8080

# 或使用Docker
docker build -t chip-interview-assistant .
docker run -p 8080:8080 chip-interview-assistant
```

## 常见问题

### Q: 讯飞ASR识别不准确？
A: 可以在config.py中调整参数：
```python
"business": {
    "language": "zh_cn",
    "accent": "mandarin",  # 可改为其他方言
    "pd": "tech"  # 技术领域优化
}
```

### Q: Claude回答太慢？
A: 可以：
1. 减少max_tokens参数
2. 使用流式输出（已实现）
3. 优化Prompt使其更简洁

### Q: 如何添加自定义知识？
A: 修改 `config.py` 中的 `SYSTEM_PROMPT`，添加特定领域的专业知识。

## API限制说明

- **讯飞ASR**: 免费版有每日调用次数限制
- **Claude API**: 按token计费，注意控制使用量

## 更新日志

### v1.0.0
- 实现基础语音识别功能
- 集成Claude AI回答
- 完成Web界面开发
- 支持流式输出

## License

MIT License

## 联系方式

如有问题或建议，欢迎提交Issue。
