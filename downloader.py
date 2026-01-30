#!/usr/bin/env python3
"""
通用文件批量下载器
支持配置化：可选择是否立即下载，或先保存链接后手动确认
"""

import asyncio
import json
import re
from pathlib import Path
from typing import List, Dict
import aiohttp
from playwright.async_api import async_playwright


# ==================== 配置 ====================
# 配置文件路径
CONFIG_FILE = Path("config.json")

# 默认配置
DEFAULT_CONFIG = {
    "base_url": "https://download.yblhdf.com/0:/",
    "target_path": "",  # 需要用户设置
    "auto_download": False,  # 是否立即下载（不询问）
    "headless": False,  # 是否无头模式
    "max_retries": 3,
    "retry_delay": 2,
    "debug": True,
    "skip_large_files": False,  # 是否跳过大文件
    "max_file_size": 100,  # 最大文件大小（MB）
}


def load_config() -> Dict:
    """加载配置文件"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
            # 合并默认配置，确保所有字段都存在
            for key, value in DEFAULT_CONFIG.items():
                if key not in config:
                    config[key] = value
            return config
    return DEFAULT_CONFIG.copy()


def save_config(config: Dict):
    """保存配置文件"""
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_download_dir(target_path: str) -> Path:
    """根据目标路径生成下载目录"""
    if not target_path:
        return Path("downloads")
    # 移除首尾斜杠，将斜杠替换为下划线
    clean_path = target_path.strip('/').replace('/', '_')
    return Path(clean_path)


def get_links_file(download_dir: Path) -> Path:
    """获取链接文件路径"""
    return download_dir / "download_links.json"


def load_links(links_file: Path) -> List[Dict]:
    """从文件加载已保存的下载链接"""
    if links_file.exists():
        with open(links_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def save_links(links: List[Dict], links_file: Path):
    """保存下载链接到文件"""
    with open(links_file, 'w', encoding='utf-8') as f:
        json.dump(links, f, ensure_ascii=False, indent=2)


async def get_file_size(url: str) -> int:
    """获取文件大小（字节）"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.head(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    size = resp.content_length
                    return size if size else 0
    except:
        pass
    return 0


async def download_file(url: str, filepath: Path, filename: str, config: Dict) -> bool:
    """下载单个文件"""
    max_retries = config.get('max_retries', 3)
    retry_delay = config.get('retry_delay', 2)
    debug = config.get('debug', True)

    for retry in range(max_retries):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url,
                    timeout=aiohttp.ClientTimeout(total=120, connect=30)
                ) as resp:
                    if resp.status == 200:
                        content_length = resp.content_length
                        downloaded = 0
                        chunk_size = 16384

                        with open(filepath, 'wb') as f:
                            async for chunk in resp.content.iter_chunked(chunk_size):
                                f.write(chunk)
                                downloaded += len(chunk)

                                if content_length and debug:
                                    progress = downloaded / content_length * 100
                                    print(f"      进度: {progress:.1f}%", end='\r')

                        if filepath.stat().st_size > 0:
                            return True
                        else:
                            filepath.unlink()
                            if retry < max_retries - 1:
                                await asyncio.sleep(retry_delay)
                            else:
                                raise Exception("下载的文件为空")
                    else:
                        raise Exception(f"HTTP状态码: {resp.status}")

        except asyncio.TimeoutError:
            if retry < max_retries - 1:
                await asyncio.sleep(retry_delay)
            else:
                raise Exception("下载超时")
        except Exception as e:
            if retry < max_retries - 1:
                await asyncio.sleep(retry_delay)
            else:
                raise e

    return False


async def collect_all_links(page, config: Dict) -> List[Dict]:
    """收集指定路径下的所有文件链接"""
    print("\n" + "=" * 60)
    print("第一阶段：收集所有下载链接")
    print("=" * 60)

    base_url = config['base_url']
    target_path = config['target_path']
    # 移除 target_path 首尾的斜杠（如果有）
    target_path = target_path.strip('/')
    entry_url = f"{base_url}{target_path}/#"

    print(f"\n访问入口页面: {entry_url}")
    await page.goto(entry_url, wait_until="domcontentloaded", timeout=60000)

    # 等待文件列表加载
    try:
        await page.wait_for_selector('table, .file-list', timeout=10000)
    except:
        pass  # 如果等待超时，继续执行
    await page.wait_for_timeout(3000)

    # 直接获取当前页面所有文件链接
    links = await get_all_file_links_from_page(page, config)

    download_dir = get_download_dir(config['target_path'])

    # 保存链接
    if links:
        links_file = get_links_file(download_dir)
        download_dir.mkdir(exist_ok=True)
        save_links(links, links_file)
        print(f"\n已保存 {len(links)} 个下载链接到 {links_file}")
    else:
        print("\n未找到任何文件")

    return links


async def get_all_file_links_from_page(page, config: Dict) -> List[Dict]:
    """直接从当前页面获取所有文件下载链接"""
    print("正在扫描页面上的文件...")

    # 先检查页面上有什么元素
    debug = config.get('debug', True)
    if debug:
        # 获取页面HTML的摘要
        page_info = await page.evaluate('''() => {
            // 查找所有可能的文件列表元素
            const allRows = document.querySelectorAll('tr, div, li');

            // 获取所有按钮和图标信息
            const allButtons = [];
            document.querySelectorAll('button, .btn, i[class*="fa"], span[onclick], div[onclick]').forEach(el => {
                allButtons.push({
                    tag: el.tagName,
                    class: el.className,
                    title: el.title || el.getAttribute('aria-label') || '',
                    text: el.textContent?.trim().substring(0, 30)
                });
            });

            // 获取文件列表的文本内容
            const fileTable = document.querySelector('table, .file-list, .list');
            let tableContent = '';
            if (fileTable) {
                tableContent = fileTable.innerText.substring(0, 1000);
            }

            return {
                totalRows: allRows.length,
                buttons: allButtons.slice(0, 20),  // 最多返回20个按钮信息
                tableContent: tableContent,
                bodyText: document.body.innerText.substring(0, 1000)
            };
        }''')
        print(f"  [调试] 页面信息: {page_info['totalRows']} 行")
        print(f"  [调试] 找到的按钮/图标:")
        for btn in page_info['buttons']:
            print(f"    - {btn}")
        print(f"  [调试] 文件列表内容: {page_info['tableContent'][:300]}...")

    # 获取所有复制按钮及其对应的文件信息
    file_infos = await page.evaluate('''() => {
        const results = [];

        // 查找所有复制链接按钮（只找复制按钮，不是其他图标按钮）
        const copyButtons = Array.from(document.querySelectorAll('i.fa-copy, i[title="复制链接"]'));

        copyButtons.forEach((btn, index) => {
            try {
                // 找到按钮所在的行/单元格
                const cell = btn.closest('td, div, li, .file-item');
                if (!cell) return;

                const row = cell.closest('tr, .file-item, .row, .item');
                if (!row) return;

                const rowText = row.innerText || row.textContent || '';
                if (!rowText) return;

                // 匹配常见文件扩展名（支持完整文件名，包括数字和中文）
                // 使用更宽松的模式，从开头匹配到扩展名
                const matchResult = rowText.match(/([^\\s]+\\.(?:docx|mp4|mp3|pdf|doc|jpg|jpeg|png|gif|zip|rar|7z|xlsx|xls|pptx|ppt|txt))/i);
                if (matchResult) {
                    results.push({
                        filename: matchResult[1].trim(),
                        buttonIndex: index
                    });
                }
            } catch (e) {
                // 忽略错误
            }
        });

        return results;
    }''')

    print(f"找到 {len(file_infos)} 个文件")

    if not file_infos:
        return []

    links = []
    copy_buttons = await page.query_selector_all('i.fa-copy, i[title="复制链接"]')

    if not copy_buttons:
        print("未找到复制按钮")
        return []

    print(f"获取 {len(file_infos)} 个文件的下载链接...")

    for idx, file_info in enumerate(file_infos, 1):
        filename = file_info['filename']
        button_index = file_info['buttonIndex']

        if button_index >= len(copy_buttons):
            continue

        try:
            # 点击复制按钮获取链接
            await copy_buttons[button_index].click()
            await page.wait_for_timeout(300)

            download_url = await page.evaluate("navigator.clipboard.readText()")

            if download_url and download_url.startswith('http'):
                # 从 URL 中提取真实的文件名（URL 编码的）
                from urllib.parse import unquote
                url_filename = unquote(download_url.split('/')[-1])
                print(f"  [{idx}/{len(file_infos)}] {url_filename}")

                links.append({
                    'folder_name': '',
                    'filename': url_filename,
                    'url': download_url
                })
                print(f"    ✓ 已获取链接")
            else:
                print(f"  [{idx}/{len(file_infos)}] {filename}")
                print(f"    ✗ 链接无效")
        except Exception as e:
            print(f"  [{idx}/{len(file_infos)}] {filename}")
            print(f"    ✗ 获取失败: {e}")

    return links


async def download_files(links: List[Dict], config: Dict):
    """下载文件"""
    print("\n" + "=" * 60)
    print("第二阶段：下载文件")
    print("=" * 60)

    download_dir = get_download_dir(config['target_path'])
    download_dir.mkdir(exist_ok=True)

    downloaded = 0
    skipped = 0
    failed = 0
    skipped_large = 0

    # 获取大文件配置
    skip_large = config.get('skip_large_files', False)
    max_size_mb = config.get('max_file_size', 100)
    max_size_bytes = max_size_mb * 1024 * 1024

    for idx, link_info in enumerate(links, 1):
        filename = link_info['filename']
        url = link_info['url']
        folder_name = link_info.get('folder_name', '')

        # 生成安全的文件名
        safe_folder = re.sub(r'[<>:"/\\|?*]', '_', folder_name) if folder_name else ''
        safe_filename = re.sub(r'[<>:"/\\|?*]', '_', filename)

        if safe_folder:
            save_filename = f"{safe_folder}-{safe_filename}"
        else:
            save_filename = safe_filename

        filepath = download_dir / save_filename

        print(f"\n[{idx}/{len(links)}] {filename}")

        # 检查是否已下载
        if filepath.exists():
            print(f"  ⊙ 已存在，跳过")
            skipped += 1
            continue

        # 检查文件大小
        if skip_large:
            file_size = await get_file_size(url)
            if file_size > max_size_bytes:
                size_mb = file_size / (1024 * 1024)
                print(f"  ⊙ 文件过大 ({size_mb:.1f}MB > {max_size_mb}MB)，跳过")
                skipped_large += 1
                continue

        # 下载文件
        try:
            print(f"  ↓ 下载中...")
            success = await download_file(url, filepath, filename, config)
            if success:
                print(f"  ✓ 完成")
                downloaded += 1
            else:
                print(f"  ✗ 下载失败")
                failed += 1
        except Exception as e:
            print(f"  ✗ 下载失败: {e}")
            failed += 1

    print("\n" + "=" * 60)
    print("下载完成！")
    print(f"新下载: {downloaded} | 已存在跳过: {skipped} | 失败: {failed}")
    if skipped_large > 0:
        print(f"大文件跳过: {skipped_large}")
    print(f"文件保存在: {download_dir.absolute()}")
    print("=" * 60)


async def main():
    """主函数"""
    # 加载配置
    config = load_config()

    # 检查目标路径
    if not config['target_path']:
        print("请先在配置文件中设置 target_path")
        print("\n配置文件示例:")
        print(json.dumps({**DEFAULT_CONFIG, "target_path": "你的路径"}, ensure_ascii=False, indent=2))
        return

    download_dir = get_download_dir(config['target_path'])
    links_file = get_links_file(download_dir)

    print("=" * 60)
    print("通用文件批量下载器")
    print("=" * 60)
    print(f"目标路径: {config['target_path']}")
    print(f"下载目录: {download_dir.absolute()}")
    print(f"链接文件: {links_file.absolute()}")
    print(f"自动下载: {'是' if config['auto_download'] else '否（需要确认）'}")

    # 检查是否已有链接文件
    existing_links = load_links(links_file)
    should_download = False

    if existing_links:
        print(f"\n发现已保存的 {len(existing_links)} 个下载链接")

        if config['auto_download']:
            should_download = True
        else:
            answer = input("是否使用已有链接下载？(y/n，默认y): ").strip().lower()
            if answer != 'n':
                should_download = True

        if should_download:
            await download_files(existing_links, config)
            return

    # 收集新链接
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=config.get('headless', False))
        context = await browser.new_context(
            viewport={'width': 1280, 'height': 720},
            permissions=['clipboard-read', 'clipboard-write']
        )
        page = await context.new_page()

        # 收集链接
        links = await collect_all_links(page, config)

        await browser.close()

        if not links:
            print("\n未找到任何文件链接")
            return

        # 询问是否下载
        if config['auto_download']:
            await download_files(links, config)
        else:
            answer = input(f"\n是否立即下载这 {len(links)} 个文件？(y/n，默认y): ").strip().lower()
            if answer != 'n':
                await download_files(links, config)
            else:
                print(f"\n链接已保存到: {links_file.absolute()}")
                print("可以稍后再次运行此脚本来下载文件")


if __name__ == "__main__":
    asyncio.run(main())
