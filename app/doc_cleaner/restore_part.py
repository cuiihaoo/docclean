import re

from .utils import calculate_time
from ..config import settings


class PartRestorer:
    """
    基于字数和标点符号规则的章节还原器
    完全按照 catalog_extractor(1).py 的逻辑实现
    """

    def __init__(self):
        # 标题长度阈值（从环境变量读取）
        self.title_length_threshold = settings.title_length_threshold

        # 定义标题模式 - 注意顺序很重要，更具体的模式要放在前面
        self.type_patterns = [
            ("type 1", r'^[一二三四五六七八九十百千]+[、\s]'),  # 一、二、三...
            ("type 2", r'^\d+\s+[^\d×÷=+\-±（）()]'),  # 1 标题内容 (更严格，排除数学表达式)
            ("type 3", r'^[\(（][一二三四五六七八九十百千]+[\)）]'),  # （一）（二）
            ("type 8", r'^\d+\.\d+\.\d+\.\d+(\s|$|[\u4e00-\u9fff])'),  # 1.1.1.1 (最具体的放最前面)
            ("type 7", r'^\d+\.\d+\.\d+(\s|$|[\u4e00-\u9fff])'),  # 1.1.1关键技术能力
            ("type 5", r'^\d+\.\d+(\s|$|[\u4e00-\u9fff])'),  # 1.1 1.2
            ("type 4", r'^\d+\.(\s|$|[\u4e00-\u9fff])'),  # 1. 2. 3. 或 1.标题 (已包含type 13的功能)
            ("type 6", r'^[\(（]\d+[\)）]'),  # （1） （2）
            ("type 9", r'^[A-Z](\s|\.|、|$)'),  # A B. C、
            ("type 10", r'^[\(（][A-Za-z]+[\)）]'),  # (A) (B)
            ("type 11", r'^[A-Za-z]+[\)）]'),  # A) b)
            ("type 12", r'^第[一二三四五六七八九十百千]+[章条]'),  # 第一章 或 第二条
        ]

        # 正文标点符号和数学符号（允许逗号、顿号在标题中出现，但禁止句号）。新增英文分号 ';' 过滤
        self.punctuations = ["。", "；", ";", "……", "？", "！", "×", "÷", "=", "+", "-", "±", "∞", "∑", "∏", "∫", "√", "∝", "≈", "≠", "≤", "≥", "∈", "∉", "∪", "∩", "⊂", "⊃", "⊆", "⊇"]

        # 数学表达式模式（用于排除误识别）
        self.math_patterns = [
            r'^\d+\s*[×÷=+\-±]\s*\d+',  # 1 × 103, 2 + 3, 等
            r'^\d+\s*[×÷]\s*10\^?\d+',  # 1 × 10^3, 2 ÷ 10^2
            r'^[a-zA-Z]\s*[=+\-]\s*',   # f = 2×, a + b
            r'^\d+\s*[（(]\s*\d+\s*[）)]',  # 1 (2), 3（4）
            r'^式[（(]\d+[）)]',  # 式（2）
        ]

        # 日期样式（用于排除“YYYY 年 MM 月 [DD 日]”整行日期被识别为标题）
        self.date_patterns = [
            r'^\d{2,4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日$',  # YYYY 年 MM 月 DD 日
            r'^\d{2,4}\s*年\s*\d{1,2}\s*月$',                   # YYYY 年 MM 月
        ]

        # 存储标题类型的栈
        self.type_stack = []

    def is_title(self, line):
        """判断是否为标题"""
        stripped = line.strip()
        if not stripped:
            return False

        # 标题条件：长度≤threshold且不含标点符号
        if len(stripped) > self.title_length_threshold:
            return False

        if any(p in stripped for p in self.punctuations):
            return False

        # 排除数学表达式
        for math_pattern in self.math_patterns:
            if re.match(math_pattern, stripped):
                return False

        # 排除日期整行
        for date_pattern in self.date_patterns:
            if re.match(date_pattern, stripped):
                return False

        # 检查是否匹配标题模式
        matched_type = None
        for type_name, pattern in self.type_patterns:
            if re.match(pattern, stripped):
                matched_type = type_name
                break

        if not matched_type:
            return False

        # 特殊过滤：括号数字格式的额外检查
        if matched_type == "type 6":  # （1）（2）格式
            # 如果以句号结尾，很可能是列表项而非标题
            if stripped.endswith('。'):
                return False
            # 对括号数字格式使用更严格的长度限制
            if len(stripped) > 15:
                return False

        return True

    def get_title_type(self, line):
        """获取标题的类型"""
        stripped = line.strip()
        for type_name, pattern in self.type_patterns:
            if re.match(pattern, stripped):
                return type_name
        return None

    def run(self, text):
        """
        运行标题识别
        返回 (is_title, title_level)
        """
        stripped = text.strip()
        if not stripped:
            return False, 0
        elif self.is_title(stripped):
            current_type = self.get_title_type(stripped)

            # 检查当前类型是否在栈中
            if current_type in self.type_stack:
                # 弹出栈顶元素，直到遇到相同的类型
                while self.type_stack and self.type_stack[-1] != current_type:
                    self.type_stack.pop()
                # 弹出相同的类型（因为它会被重新入栈）
                if self.type_stack and self.type_stack[-1] == current_type:
                    self.type_stack.pop()

            # 将当前类型入栈
            self.type_stack.append(current_type)

            # 使用栈长度作为层级
            title_level = len(self.type_stack)
            return True, title_level
        else:
            return False, 0


@calculate_time
def restore_part_regex_stack(pages, inner_outlines=None):
    """
    章节还原，修改page.lines[].is_title及title_level
    基于新版识别方案重构，完全基于栈式层级管理
    inner_outlines参数保留兼容性，但不再使用
    """
    part_restorer = PartRestorer()

    # 对lines做标题层级识别
    if pages is not None:
        for page in pages:
            for line in page.lines:
                is_title, title_level = part_restorer.run(line.text)
                line.is_title = is_title
                line.title_level = title_level
