# -*- coding: utf-8 -*-
"""
知识星球爬虫
支持按时间范围和关键词提取帖子
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from urllib.parse import quote_plus

from playwright.sync_api import sync_playwright


class ZsxqCrawler:
    """知识星球爬虫类"""

    def __init__(
        self,
        group_id: str = "48411514112588",
        headless: bool = True,
    ):
        self.group_id = group_id
        self.headless = headless
        self.base_url = f"https://wx.zsxq.com/group/{group_id}"
        # 使用持久化目录保存登录状态
        self.user_data_dir = Path("zsxq_browser_data")
        self.topics_data = []

    def login(self):
        """登录知识星球"""
        max_retries = 3
        retry_delay = 2

        for attempt in range(max_retries):
            try:
                with sync_playwright() as p:
                    # 使用持久化上下文，登录状态会自动保存
                    context = p.chromium.launch_persistent_context(
                        user_data_dir=str(self.user_data_dir),
                        headless=False,  # 登录时必须显示浏览器
                        viewport={'width': 1280, 'height': 800},
                    )

                    # 检查是否已有页面（可能已有登录状态）
                    if len(context.pages) > 0:
                        page = context.pages[0]
                    else:
                        page = context.new_page()

                    # 先验证是否已经登录
                    print("检查登录状态...")
                    page.goto(self.base_url, wait_until="networkidle")
                    time.sleep(3)

                    try:
                        # 尝试找到帖子元素，说明已登录
                        page.wait_for_selector("app-topic-header", timeout=10000)
                        print("已登录！跳过登录步骤")
                        context.close()
                        return True
                    except Exception:
                        print("未登录，需要扫码登录")

                    # 需要手动登录
                    print("请在浏览器中完成登录...")
                    print("1. 等待二维码加载")
                    print("2. 使用微信扫描二维码")
                    print("3. 登录成功后看到帖子内容，按回车键...")

                    # 等待页面完全加载并显示二维码
                    time.sleep(15)

                    print(f"页面标题: {page.title()}")
                    print(f"页面 URL: {page.url}")

                    # 等待用户登录
                    input("登录完成后按回车键...")

                    # 验证登录
                    try:
                        page.wait_for_selector("app-topic-header", timeout=10000)
                        print("登录成功！")
                        print("登录状态已自动保存到 zsxq_browser_data 目录")
                        context.close()
                        return True
                    except Exception as e:
                        print(f"登录失败或超时: {e}")
                        # 截图保存用于调试
                        page.screenshot(path="login_debug.png")
                        print("已保存截图到 login_debug.png")
                        context.close()
                        return False

            except Exception as e:
                error_msg = str(e)
                # 只对连接错误重试
                if "ERR_CONNECTION_CLOSED" in error_msg and attempt < max_retries - 1:
                    print(f"连接失败，{retry_delay}秒后重试 ({attempt + 1}/{max_retries})...")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # 指数退避
                    continue
                # 其他错误或重试次数用尽，抛出异常
                raise

        return False

    def _date_to_iso_time(self, date_str: str, is_start: bool = True) -> str:
        """将 YYYY-MM-DD 转换为 ISO 时间格式

        Args:
            date_str: 日期字符串，格式 YYYY-MM-DD
            is_start: 是否为开始时间（开始时间用 00:00:00，结束时间用 23:59:59）

        Returns:
            ISO 8601 格式时间字符串，如 2021-12-01T00:00:00.000+0800
        """
        time_part = "00:00:00.000" if is_start else "23:59:59.999"
        return f"{date_str}T{time_part}+0800"

    def _parse_topic(self, topic_element):
        """解析单个帖子元素

        Args:
            topic_element: <app-topic> 元素

        Returns:
            dict: {"author": str, "date": str, "content": str}
        """
        try:
            # 提取作者 - 从 app-topic-header 中获取
            author_el = topic_element.query_selector("app-topic-header .role.owner, app-topic-header .role.member")
            author = author_el.inner_text().strip() if author_el else "未知"

            # 提取时间 - 从 app-topic-header 中获取
            date_el = topic_element.query_selector("app-topic-header .date")
            date_text = date_el.inner_text().strip() if date_el else ""

            # 提取内容 - 从 app-talk-content 中获取
            content_el = topic_element.query_selector("app-talk-content .content")
            content = content_el.inner_text().strip() if content_el else ""

            return {
                "author": author,
                "date": date_text,
                "content": content,
            }
        except Exception as e:
            print(f"解析帖子失败: {e}")
            return None

    def _filter_by_date(self, topic_data, start_date=None, end_date=None):
        """按日期过滤帖子"""
        if not start_date and not end_date:
            return True

        try:
            # 解析日期（格式：2026-01-16 14:28）
            topic_date_str = topic_data["date"].split()[0]  # 取日期部分
            topic_date = datetime.strptime(topic_date_str, "%Y-%m-%d")

            if start_date:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
                if topic_date < start_dt:
                    return False

            if end_date:
                end_dt = datetime.strptime(end_date, "%Y-%m-%d")
                if topic_date > end_dt:
                    return False

            return True
        except Exception as e:
            print(f"日期解析失败: {e}")
            return True

    def _filter_by_keyword(self, topic_data, keyword=None):
        """按关键词过滤帖子"""
        if not keyword:
            return True
        return keyword.lower() in topic_data["content"].lower()

    def crawl(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        keyword: Optional[str] = None,
        max_scroll: int = 100,
    ):
        """爬取帖子

        Args:
            start_date: 开始日期，格式 YYYY-MM-DD
            end_date: 结束日期，格式 YYYY-MM-DD
            keyword: 关键词，为空则提取所有
            max_scroll: 最大滚动次数
        """
        with sync_playwright() as p:
            # 使用持久化上下文，自动读取已保存的登录状态
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(self.user_data_dir),
                headless=self.headless,
                viewport={'width': 1280, 'height': 800},
            )

            # 检查是否已有页面
            if len(context.pages) > 0:
                page = context.pages[0]
            else:
                page = context.new_page()

            page.goto(self.base_url, wait_until="networkidle")
            time.sleep(3)

            # 验证登录状态
            try:
                page.wait_for_selector("app-topic-header", timeout=10000)
            except Exception:
                print("未登录或登录已过期，请先运行 login() 方法")
                context.close()
                return

            print(f"开始爬取（API 拦截模式）...")
            print(f"时间范围: {start_date or '不限'} ~ {end_date or '不限'}")
            print(f"关键词: {keyword or '不限'}")

            seen_count = 0
            filtered_count = 0
            should_stop = False  # 提前结束标志
            seen_hashes = set()  # O(1) 去重集合
            last_seen_count = 0  # 用于检测是否有新帖子

            # 性能统计
            total_query_time = 0
            total_parse_time = 0

            # API 配置
            api_url = "https://api.zsxq.com/v2/groups/48411514112588/topics"

            # 使用 Playwright 的 API request（自动继承所有认证信息）
            api_request = context.request

            # 循环请求 API
            end_time = None
            request_count = 0
            max_retries = 100

            while request_count < max_scroll:
                # 构建基础参数
                params = {
                    "scope": "all",
                    "count": "30" #<=30
                }

                # 添加时间范围参数
                if request_count == 0:
                    # 首次请求：使用 begin_time 和 end_time
                    if start_date:
                        params["begin_time"] = self._date_to_iso_time(start_date, is_start=True)
                    if end_date:
                        params["end_time"] = self._date_to_iso_time(end_date, is_start=False)
                else:
                    # 后续请求：保持 begin_time，使用 end_time 分页
                    if start_date:
                        params["begin_time"] = self._date_to_iso_time(start_date, is_start=True)
                    params["end_time"] = end_time  # 分页用

                # 构建 URL
                query_str = "&".join(f"{k}={quote_plus(str(v), safe='')}" for k, v in params.items())
                url = f"{api_url}?{query_str}"

                # 添加延迟避免触发限流（首次请求除外）
                if request_count > 0:
                    time.sleep(0.5)

                # 计时：API 请求
                t0 = time.time()

                # 调试：打印请求的 URL
                if request_count == 0:
                    print(f"[调试] 第一次请求的 URL: {url}")

                # 重试循环
                for retry in range(max_retries + 1):
                    try:
                        # 使用 Playwright 的 API 发送请求（自动携带所有必要的请求头和 cookies）
                        response = api_request.get(url)
                        data = response.json()

                        # 检查响应
                        if not data.get("succeeded"):
                            error_code = data.get("code")
                            if error_code == 1059 and retry < max_retries:
                                wait_time = 1 #(retry + 1) * 5  # 递增等待时间: 5s, 10s, 15s
                                #print(f"\nAPI 限流 (1059)，等待 {wait_time} 秒后重试 ({retry + 1}/{max_retries})...")
                                time.sleep(wait_time)
                                continue  # 重试
                            else:
                                print(f"\nAPI 请求失败: {data}")
                                # 跳出两层循环
                                request_count = max_scroll
                                break

                        # 成功获取数据
                        total_query_time += time.time() - t0
                        break  # 退出重试循环，继续处理数据

                    except Exception as e:
                        print(f"\n请求异常: {e}")
                        if retry < max_retries:
                            print(f"等待 5 秒后重试...")
                            time.sleep(5)
                            continue
                        else:
                            # 跳出两层循环
                            request_count = max_scroll
                            break
                else:
                    # 重试次数用尽，跳出主循环
                    break

                # 如果之前因为错误跳出了，需要检查是否应该继续
                if request_count >= max_scroll:
                    break

                topics = data.get("resp_data", {}).get("topics", [])

                if not topics:
                    print(f"\n没有更多帖子了")
                    break

                # 计时：处理数据
                t0 = time.time()
                for topic in topics:
                    try:
                        # 提取数据
                        content = topic.get("talk", {}).get("text", "")
                        if not content:
                            continue

                        author = topic.get("talk", {}).get("owner", {}).get("name", "未知")
                        create_time = topic.get("create_time", "")

                        # O(1) 去重检查
                        content_hash = hash(content)
                        if content_hash in seen_hashes:
                            continue
                        seen_hashes.add(content_hash)

                        seen_count += 1

                        # 解析时间（只解析一次，同时用于判断和显示）
                        formatted_time = ""
                        topic_dt = None

                        if create_time:
                            try:
                                # 处理时区格式: +0800 -> +08:00
                                time_str = create_time
                                if "+" in time_str:
                                    parts = time_str.rsplit("+", 1)
                                    if len(parts) == 2 and len(parts[1]) == 4 and parts[1].isdigit():
                                        time_str = parts[0] + "+" + parts[1][:2] + ":" + parts[1][2:]
                                topic_dt = datetime.fromisoformat(time_str)
                                formatted_time = topic_dt.strftime("%Y-%m-%d %H:%M")
                            except Exception:
                                # 降级为只显示日期
                                formatted_time = create_time.split("T")[0] if "T" in create_time else create_time

                        topic_data = {
                            "author": author,
                            "date": formatted_time,
                            "content": content,
                            "create_time": create_time  # 保留原始时间用于分页
                        }

                        # 应用过滤条件
                        if self._filter_by_date(topic_data, start_date, end_date) and \
                           self._filter_by_keyword(topic_data, keyword):
                            self.topics_data.append(topic_data)
                            filtered_count += 1
                            print(f"\r已获取: {filtered_count} 条", end="", flush=True)

                        # 更新 end_time 为最后一条帖子的时间
                        end_time = create_time
                    except Exception as e:
                        print(f"\n处理帖子失败: {e}")
                        continue

                total_parse_time += time.time() - t0

                # 如果这一批没有新帖子（都是重复的），说明已经到底了
                if seen_count == last_seen_count:
                    print(f"\n没有更多新帖子了，停止爬取")
                    break
                last_seen_count = seen_count

                # 检查是否需要提前结束
                if should_stop:
                    break

                # 每 10 次请求打印一次统计
                if (request_count + 1) % 10 == 0:
                    avg_query = total_query_time / (request_count + 1)
                    avg_parse = total_parse_time / (request_count + 1)
                    print(f"\n[性能统计] 平均: 请求={avg_query:.3f}s, 解析={avg_parse:.3f}s,日期：{formatted_time}")

                print(f"\r请求中... {request_count+1}/{max_scroll} (已见: {seen_count}, 符合: {filtered_count})", end="", flush=True)

                # 增加请求计数
                request_count += 1

            print(f"\n爬取完成！共获取 {len(self.topics_data)} 条符合条件的帖子")
            context.close()

    def save_json(self, filename: str = "topics.json"):
        """保存为 JSON 格式"""
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(self.topics_data, f, ensure_ascii=False, indent=2)
        print(f"JSON 已保存到: {filename}")

    def save_markdown(self, filename: str = "topics.md"):
        """保存为 Markdown 格式"""
        with open(filename, "w", encoding="utf-8") as f:
            f.write("# 知识星球帖子\n\n")

            for topic in self.topics_data:
                f.write(f"## {topic['date']} | {topic['author']}\n\n")
                f.write(f"{topic['content']}\n\n")
                f.write("---\n\n")

        print(f"Markdown 已保存到: {filename}")


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="知识星球爬虫")
    parser.add_argument("--group-id", default="48411514112588", help="群组 ID")
    parser.add_argument("--start-date", help="开始日期 (YYYY-MM-DD)")
    parser.add_argument("--end-date", help="结束日期 (YYYY-MM-DD)")
    parser.add_argument("--keyword", help="关键词")
    parser.add_argument("--max-scroll", type=int, default=100, help="最大滚动次数")
    parser.add_argument("--head", action="store_true", help="显示浏览器（观察模式）")

    args = parser.parse_args()

    crawler = ZsxqCrawler(group_id=args.group_id, headless=not args.head)

    # 先登录
    if not crawler.login():
        print("登录失败，退出")
        return

    # 爬取
    crawler.crawl(
        start_date=args.start_date,
        end_date=args.end_date,
        keyword=args.keyword,
        max_scroll=args.max_scroll,
    )

    # 保存
    crawler.save_json(f"topics_{args.start_date}_{args.end_date}_{args.keyword}.json")
    crawler.save_markdown(f"topics_{args.start_date}_{args.end_date}_{args.keyword}.md")


if __name__ == "__main__":
    main()
