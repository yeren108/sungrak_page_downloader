# 圣乐页面下载器 (Sungrak Page Downloader)

基于 Playwright 和 aiohttp 的文件批量下载器，支持断点续传。

## 功能特点

- 自动扫描指定路径下的所有文件
- 支持断点续传（保存下载链接，只下载缺失文件）
- 可配置是否立即下载或手动确认
- 支持多种文件格式
- 自动重试机制
- 进度显示

## 安装

```bash
# 安装 Python 依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium
```

## 配置

**首次使用**：复制配置文件模板
```bash
cp config.example.json config.json
```

然后编辑 `config.json` 文件：

```json
{
  "base_url": "https://download.yblhdf.com/0:/",
  "target_path": "你的目标路径/",
  "auto_download": false,
  "headless": false,
  "max_retries": 3,
  "retry_delay": 2,
  "debug": false,
  "skip_large_files": false,
  "max_file_size": 100
}
```

| 配置项 | 说明 |
|--------|------|
| `base_url` | 基础URL（通常不需要修改） |
| `target_path` | 目标路径（必填） |
| `auto_download` | 是否立即下载（true=直接下载，false=需要确认） |
| `headless` | 是否无头模式（true=后台运行） |
| `max_retries` | 下载失败时最大重试次数 |
| `retry_delay` | 重试延迟（秒） |
| `debug` | 调试模式（输出详细日志） |
| `skip_large_files` | 是否跳过大文件（true=跳过超过 max_file_size 的文件） |
| `max_file_size` | 最大文件大小（MB） |

## 使用方法

```bash
python downloader.py
```

### 工作流程

1. **第一阶段：收集链接**
   - 访问目标路径
   - 扫描所有文件
   - 点击复制按钮获取下载链接
   - 保存到 `download_links.json`

2. **第二阶段：下载文件**
   - 遍历所有链接
   - 跳过已下载的文件
   - 下载缺失的文件
   - 显示下载进度

### 断点续传

下载链接保存后，下次运行会：
- 检测已有的链接文件
- 询问是否使用已有链接下载
- 只下载缺失的文件，跳过已存在的

## 文件结构

```
sungrak_page_downloader/
├── downloader.py       # 主程序
├── config.json         # 配置文件
├── requirements.txt    # Python依赖
├── download_links.json # 下载链接（自动生成）
└── [下载的文件]
```

## 常见问题

### 1. 找不到任何文件

- 检查 `target_path` 是否正确
- 确认目标路径在浏览器中可以正常访问
- 开启 `debug: true` 查看详细日志

### 2. 下载失败

- 检查网络连接
- 增加 `max_retries` 和 `retry_delay`
- 查看具体错误信息

### 3. 文件名乱码

- 脚本自动从 URL 解码文件名，应该不会有此问题
- 如有问题请提 issue

## 示例

### 下载单个目录的文件

```json
{
  "target_path": "02.培养同工（xxx牧师）/上帝的意图/文字/",
  "auto_download": true
}
```

### 跳过大文件（超过100MB）

```json
{
  "target_path": "视频文件/",
  "auto_download": true,
  "skip_large_files": true,
  "max_file_size": 100
}
```

### 自定义最大文件大小为 500MB

```json
{
  "target_path": "大文件目录/",
  "auto_download": true,
  "skip_large_files": true,
  "max_file_size": 500
}
```

## 依赖

- Python 3.8+
- playwright
- aiohttp
