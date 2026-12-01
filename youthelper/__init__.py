"""优题助手 —— 优题网作业答案提取与自动作答工具。

用法概览：

    from youthelper import YouTiAPI, SolvePlan, export

    api = YouTiAPI()
    api.login("手机号", "密码")
    paper = parse_paper(api.library_paper(37851))
    plan = SolvePlan(paper)
    html = export(paper, "html", plan)
"""
from .api import APIError, YouTiAPI
from .config import Config
from .exporter import export, paper_csv, paper_html, paper_json, paper_markdown, paper_text
from .models import Paper, parse_paper
from .solver import SolvePlan

__version__ = "1.6.0"
__all__ = [
    "APIError", "YouTiAPI", "Config", "Paper", "SolvePlan", "parse_paper",
    "export", "paper_text", "paper_markdown", "paper_json", "paper_csv", "paper_html",
    "__version__",
]
