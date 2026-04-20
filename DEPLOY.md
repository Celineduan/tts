# 芯片战略岗面试助手 - 部署指南

## 目录

1. [本地开发环境部署](#本地开发环境部署)
2. [生产环境部署](#生产环境部署)
3. [Docker部署](#docker部署)
4. [云端部署](#云端部署)
5. [常见问题排查](#常见问题排查)

---

## 本地开发环境部署

### 系统要求

- Python 3.8 或更高版本
- 至少 2GB 内存
- 网络连接（用于API调用）
- 麦克风设备（语音输入模式）

### 步骤1: 克隆/创建项目

```bash
# 创建项目目录
mkdir chip_interview_assistant
cd chip_interview_assistant

# 复制所有项目文件到该目录
```

### 步骤2: 创建虚拟环境

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Linux/Mac:
source venv/bin/activate

# Windows:
venv\Scripts\activate
```

### 步骤3: 安装依赖

```bash
pip install -r requirements.txt
```

### 步骤4: 配置API密钥

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，填入你的API密钥
nano .env  # 或使用其他编辑器
```

在 `.env` 文件中填入：

```env
XUNFEI_APPID=你的讯飞APPID
XUNFEI_API_KEY=你的讯飞API_KEY
XUNFEI_API_SECRET=你的讯飞API_SECRET
CLAUDE_API_KEY=你的Claude_API_KEY
```

### 步骤5: 运行服务

#### 模式A: 完整版（语音输入 + 实时识别）

```bash
python main.py
```

访问 http://localhost:8080

#### 模式B: 文本版（无需讯飞API，手动输入问题）

```bash
python main.py text
```

访问 http://localhost:8080

#### 模式C: 命令行测试模式

```bash
python main.py test
```

---

## 生产环境部署

### 使用Gunicorn (Linux/Mac)

```bash
# 安装Gunicorn
pip install gunicorn uvicorn

# 使用Gunicorn运行
gunicorn main:app \
    -w 4 \
    -k uvicorn.workers.UvicornWorker \
    -b 0.0.0.0:8080 \
    --timeout 120 \
    --keep-alive 5
```

### 使用Systemd服务 (Linux)

创建服务文件 `/etc/systemd/system/chip-interview.service`：

```ini
[Unit]
Description=Chip Interview Assistant
After=network.target

[Service]
Type=simple
User=your_username
WorkingDirectory=/path/to/chip_interview_assistant
Environment=PATH=/path/to/venv/bin
ExecStart=/path/to/venv/bin/python main.py text
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl enable chip-interview
sudo systemctl start chip-interview
sudo systemctl status chip-interview
```

### 使用Nginx反向代理

Nginx配置示例：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;

        # WebSocket支持
        proxy_read_timeout 86400;
    }
}
```

---

## Docker部署

### 步骤1: 构建镜像

```bash
docker build -t chip-interview-assistant:latest .
```

### 步骤2: 运行容器

```bash
# 方式1: 直接运行
docker run -d \
    --name chip-interview \
    -p 8080:8080 \
    -e XUNFEI_APPID=your_appid \
    -e XUNFEI_API_KEY=your_api_key \
    -e XUNFEI_API_SECRET=your_api_secret \
    -e CLAUDE_API_KEY=your_claude_key \
    chip-interview-assistant:latest

# 方式2: 使用docker-compose
docker-compose up -d
```

### 步骤3: 查看日志

```bash
docker logs -f chip-interview
```

### 步骤4: 停止服务

```bash
docker-compose down
# 或
docker stop chip-interview && docker rm chip-interview
```

---

## 云端部署

### 部署到阿里云ECS

```bash
# 1. 购买ECS实例（推荐2核4G以上）
# 2. 安全组开放8080端口
# 3. SSH连接到服务器

# 安装Docker
curl -fsSL https://get.docker.com | sh
sudo systemctl enable docker
sudo systemctl start docker

# 部署应用
git clone <your-repo>
cd chip_interview_assistant
docker-compose up -d
```

### 部署到腾讯云轻量应用服务器

```bash
# 类似阿里云部署步骤
# 注意防火墙规则开放8080端口
```

### 部署到Heroku

创建 `Procfile`：

```
web: python main.py text
```

部署：

```bash
# 安装Heroku CLI
# 登录Heroku
heroku login

# 创建应用
heroku create chip-interview-assistant

# 设置环境变量
heroku config:set CLAUDE_API_KEY=your_key

# 部署
git push heroku main
```

### 部署到Vercel (仅前端)

由于需要WebSocket和后端服务，Vercel Serverless Functions不完全适用。建议使用：

1. Railway.app
2. Render.com
3. Fly.io

#### Railway部署示例

```bash
# 安装Railway CLI
npm install -g @railway/cli

# 登录
railway login

# 初始化项目
railway init

# 部署
railway up

# 设置环境变量
railway variables set CLAUDE_API_KEY=your_key
```

---

## 常见问题排查

### 问题1: 讯飞ASR连接失败

**症状**: 日志显示WebSocket连接错误

**解决方案**:
```bash
# 1. 检查API密钥是否正确
cat config.py | grep XUNFEI

# 2. 检查网络连接
curl -I https://iat-api.xfyun.cn

# 3. 检查时间同步（鉴权依赖正确时间）
date
sudo ntpdate -s time.google.com
```

### 问题2: Claude API返回错误

**症状**: 回答生成失败或超时

**解决方案**:
```bash
# 1. 检查API密钥
curl https://api.anthropic.com/v1/models \
  --header "x-api-key: your_key" \
  --header "anthropic-version: 2023-06-01"

# 2. 检查账户余额
# 登录 https://console.anthropic.com/ 查看

# 3. 检查网络
ping api.anthropic.com
```

### 问题3: 麦克风无法访问

**症状**: 浏览器无法获取麦克风权限

**解决方案**:

1. **本地部署**: 确保使用 `localhost` 或 `https` 访问
2. **检查权限**: 浏览器地址栏点击锁图标，允许麦克风
3. **检查设备**: 确保麦克风已连接且未被其他应用占用

```bash
# Linux检查音频设备
arecord -l

# Mac检查音频设备
system_profiler SPAudioDataType
```

### 问题4: WebSocket连接断开

**症状**: 页面显示"已断开"

**解决方案**:

1. 检查防火墙设置
2. 确保Nginx配置支持WebSocket
3. 检查服务器资源是否充足

```bash
# 检查WebSocket连接
curl -i -N \
  -H "Connection: Upgrade" \
  -H "Upgrade: websocket" \
  -H "Host: localhost:8080" \
  -H "Origin: http://localhost:8080" \
  http://localhost:8080/ws
```

### 问题5: 依赖安装失败

**症状**: pip install 报错

**解决方案**:

```bash
# 升级pip
pip install --upgrade pip

# 安装系统依赖 (Ubuntu/Debian)
sudo apt-get install python3-dev portaudio19-dev

# 安装系统依赖 (Mac)
brew install portaudio

# 使用conda安装pyaudio
conda install pyaudio
```

---

## 性能优化

### 1. 启用Gzip压缩

Nginx配置添加：

```nginx
gzip on;
gzip_types text/plain text/css application/json application/javascript text/xml;
```

### 2. 使用Redis缓存（可选）

对于常见问题，可以缓存Claude的回答：

```python
# 在 llm_service.py 中添加缓存逻辑
import hashlib
from functools import lru_cache

@lru_cache(maxsize=100)
def get_cached_answer(question_hash):
    # 缓存逻辑
    pass
```

### 3. 调整并发数

```bash
# Gunicorn工作进程数 = 2 * CPU核心数 + 1
gunicorn -w 4 main:app
```

---

## 安全建议

1. **API密钥保护**
   - 使用环境变量，不要硬编码
   - 定期轮换密钥
   - 使用密钥管理服务（如AWS Secrets Manager）

2. **HTTPS部署**
   - 生产环境必须使用HTTPS
   - 使用Let's Encrypt免费证书

3. **访问控制**
   - 添加IP白名单
   - 实现简单的认证机制

4. **日志管理**
   - 定期清理日志
   - 不要记录敏感信息

---

## 监控和日志

### 查看实时日志

```bash
# Docker
docker logs -f chip-interview

# Systemd
sudo journalctl -u chip-interview -f

# 直接运行
python main.py 2>&1 | tee app.log
```

### 健康检查

添加健康检查端点：

```python
# 在 main.py 中添加
async def health_check(request):
    return web.json_response({
        'status': 'ok',
        'timestamp': datetime.now().isoformat()
    })

app.router.add_get('/health', health_check)
```

---

## 更新和维护

### 更新代码

```bash
# 拉取最新代码
git pull origin main

# 重启服务
docker-compose restart
# 或
sudo systemctl restart chip-interview
```

### 备份配置

```bash
# 备份配置文件
cp config.py config.py.backup
cp .env .env.backup
```

---

如有其他问题，请查看项目README.md或提交Issue。
