import re
from pprint import pformat
from typing import List, Optional

import wordninja

from .element import Part
from app.core.logger import logger
from .utils import calculate_time

FULL_PROCESS_LIST = [
    "remove_low_quality_table",                    # 去除低质表格
    "convert_m_number_superscript",    # 替换将"m2"替换为m²,将"m3"替换为m³
    # "remove_surrounded_by_underline",  # 删除被下划线包围的文字

    # "remove_image_table_caption",      # 去除图注及表注
    "remove_accessory",                # 去除见附件
    "remove_quoted_text",              # 去除引用文字
    "remove_html_tag",                 # 去除html标签
    "remove_url",                      # 去除URLs

    "remove_duplicate_ch_en_num_ten",  # 删除重复的中英文或数字连续出现10次以上
    "replace_duplicate_ch",            # 连续重复3次及以上的汉字替换为1个
    "remove_duplicate_paragraph",      # 去除重复段落
    "convert_ellipsis",                # 中英文省略号替换

    "remove_useless_unicode_char",     # 去除文档出现的无用字符
    "remove_special_placeholders",     # 去除文档出现的占位符
    "remove_special_placeholders2",    # 去除文档出现的颜色字样
    "remove_continuous_underline",     # 去除文档中出现的连续出现3个及以上的下划线

    "remove_mailbox",                  # 去除邮箱
    "remove_name_paras",               # 去除文档开头出现的那种连续出现的人名
    "remove_drafting_units",           # 去除文档开头出现的连续起草单位
    "remove_phone_number",             # 移除电话号码
    "remove_trader_information",       # 去除成交人联系方式

    "reorg_title_content",           # 章节标题和内容重组
    "clean_whitespace",                # 去除前后空格，注意考虑表格型段落
    "remove_space_in_ch",              # 去除中文间空格
    "insert_space_between_ch_en",      # 中英文间插入空格
    # "split_continuous_en",             # 插入连续英文字母间的单词空格
]


BASIC_PROCESS_LIST = [
    #"remove_low_quality_table",                    # 去除低质表格
    #"convert_m_number_superscript",    # 替换将"m2"替换为m²,将"m3"替换为m³
    # "remove_surrounded_by_underline",  # 删除被下划线包围的文字

    # "remove_image_table_caption",      # 去除图注及表注
    #"remove_accessory",                # 去除见附件
    #"remove_quoted_text",              # 去除引用文字
    #"remove_html_tag",                 # 去除html标签
    #"remove_url",                      # 去除URLs

    #"remove_duplicate_ch_en_num_ten",  # 删除重复的中英文或数字连续出现10次以上
    #"replace_duplicate_ch",            # 连续重复3次及以上的汉字替换为1个
    # "remove_duplicate_paragraph",      # 去除重复段落
    #"convert_ellipsis",                # 中英文省略号替换

    # "remove_useless_unicode_char",     # 去除文档出现的无用字符
    # "remove_special_placeholders",     # 去除文档出现的占位符
    #"remove_special_placeholders2",    # 去除文档出现的颜色字样
    #"remove_continuous_underline",     # 去除文档中出现的连续出现3个及以上的下划线

    #"remove_mailbox",                  # 去除邮箱
    #"remove_name_paras",               # 去除文档开头出现的那种连续出现的人名
    #"remove_drafting_units",           # 去除文档开头出现的连续起草单位
    #"remove_phone_number",             # 移除电话号码
    #"remove_trader_information",       # 去除成交人联系方式

    "reorg_title_content",           # 章节标题和内容重组
    #"clean_whitespace",                # 去除前后空格，注意考虑表格型段落
    #"remove_space_in_ch",              # 去除中文间空格
    #"insert_space_between_ch_en",      # 中英文间插入空格
    # "split_continuous_en",             # 插入连续英文字母间的单词空格
]




def remove_space_in_ch(parts: List[Part]):
    """
    捕获中文字符、空格（包括全角空格）和中文字符，确保连续中文内部没有空格
    暂时只对paras做处理，未对title做处理，防止类似"一 引文"的标题丢失空格
    """
    pattern = re.compile(r"([\u4e00-\u9fa5]+)[ 　]+(?=[\u4e00-\u9fa5])")

    for part in parts:
        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub(r"\1", para)

    return parts


def insert_space_between_ch_en(parts: List[Part]):
    """
    # 匹配中文字符 + 英文字母 或者 英文字母 + 中文字符，在中英文字符之间加上一个空格
    """
    pattern = re.compile(r"([\u4e00-\u9fa5])([a-zA-Z])|([a-zA-Z])([\u4e00-\u9fa5])")

    # 替换为加上空格的形式
    def repl(match):
        if match.group(1) and match.group(2):
            return f"{match.group(1)} {match.group(2)}"
        elif match.group(3) and match.group(4):
            return f"{match.group(3)} {match.group(4)}"
        return match.group(0)

    for part in parts:
        part.title = pattern.sub(repl, part.title)
        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub(repl, para)

    return parts


def convert_m_number_superscript(parts: List[Part]):
    """
    # 替换将"m2"替换为m²,将"m3"替换为m³，其余Unicode Superscripts and Subscripts区暂不考虑
    """
    pattern = re.compile(r"m[23]")

    def repl(match):
        # 根据不同的情况进行替换
        if match.group(0) == "m2":
            return "m²"
        elif match.group(0) == "m3":
            return "m³"
        else:
            return match.group(0)

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub(repl, title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub(repl, para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"m上标替换: {pformat(pattern_text)}")

    return parts


def replace_duplicate_ch(parts: List[Part]):
    """
    # 连续重复3次及以上的汉字替换为1个
    """
    pattern = re.compile(r"([\u4e00-\u9fa5])\1{2,}")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub(r"\1", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub(r"\1", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"替换连续出现3次以上汉字为1个，上下文: {pattern_text}")

    return parts


def remove_duplicate_ch_en_num_ten(parts: List[Part]):
    """
    # 重复的中英文或数字连续出现10次以上, 删除
    """
    pattern = re.compile(r"([\u4e00-\u9fa5a-zA-Z0-9])\1{9,}")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(
            f"去除重复的中英文或数字连续出现10次以上，上下文: {pattern_text}"
        )

    return parts


def remove_surrounded_by_underline(parts: List[Part]):
    """
    # 去除_xxx_
    """
    pattern = re.compile(r"_[\u4e00-\u9fa5a-zA-Z0-9]+_")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除下划线上的文字，上下文: {pattern_text}")

    return parts


def remove_quoted_text(parts: List[Part]) -> List[Part]:
    """
    #  具体要求参照xxx。、(见附件xxx)、(可参照图xxx)、(可参考下表[:：])、详见《中文》、（此件不公开发布，****)
    """
    pattern = re.compile(r'(具体要求参照.*?[。！？,；;、]|详见《[\u4e00-\u9fa5]+》|[(（]+见?附件\s?[\da-zA-Z]{,2}[)）]+ |[(（]+可?参[考照]+图\s?[\da-zA-Z]{,2}[)）]+|可?参[考照]+下表[:：]|[(（]+详见附\s?[\da-zA-Z]{,2}[)）]+|[(（]+此件不公开发布[，,]\s?[\u4e00-\u9fa5\da-zA-Z]+[)）]+)')

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除引用类文字，上下文: {pformat(pattern_text)}")

    return parts


@calculate_time
def remove_duplicate_paragraph(parts: List[Part]) -> List[Part]:
    """
    去除重复段落
    1. 在同一章节内去除重复段落
    2. 在全文去除较长的重复段落，长度大于50
    """
    deleted_paras_text = set()
    for part in parts:
        seen_local = set()
        deleted_paras_index = set()
        for para_i, para in enumerate(part.paras):
            if para not in seen_local:
                seen_local.add(para)
            elif len(para) > 20:
                deleted_paras_index.add(para_i)
                deleted_paras_text.add(para)

            # if para not in seen_global:
            #     seen_global.add(para)
            # elif len(para) > 50:
            #     deleted_paras_index.add(para_i)
            #     deleted_paras_text.add(para)

        for para_index in sorted(deleted_paras_index, reverse=True):
            part.paras.pop(para_index)

    if len(deleted_paras_text) != 0:
        logger.warning(f"去除重复段落: {pformat(deleted_paras_text)}")

    return parts



def remove_phone_number(parts: List[Part]):
    """去除移动电话号码和固定电话号码"""
    mobile_directory_number = r"""(?:\+?86-?)?1(?:3\d{3}|5[^4\D]\d{2}|8\d{3}|7(?:[0-35-9]\d{2}|4(?:0\d|1[0-2]|9\d))|9[0-35-9]\d{2}|6[2567]\d{2}|4(?:(?:10|4[01])\d{3}|[68]\d{4}|[579]\d{2}))\d{6}"""
    landline_number = r"0(1\d|2\d|[3-9]\d{2})-\d{7,8}"
    pattern = re.compile(f"{mobile_directory_number}|{landline_number}")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        matches = pattern.finditer(title)
        for match in matches:
            pattern_text.append(match.group(0))

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            matches = pattern.finditer(para)
            for match in matches:
                pattern_text.append(match.group(0))

    if len(pattern_text) != 0:
        logger.warning(f"去除电话号码: {pattern_text}")

    return parts


def remove_name_paras(parts: List[Part]) -> List[Part]:
    """
    去除文档开头出现的那种连续出现的人名
    """
    name_pattern_start = r"(?:起草人|审核人|编制|责任编辑|责任校对|责任印制|装帧设计|主编|组长|联系人|编委会|工作人员|编写人)[:：]"
    max_parts_depth = min(7, len(parts))

    deleted_text = []
    for part in parts[:max_parts_depth]:
        deleted_name_l = []
        paras = part.paras
        for para_i, para in enumerate(paras):
            name_res = re.search(name_pattern_start, para)
            if name_res:
                deleted_name_l.append(para_i)
                deleted_text.append(para)

        for name_i in sorted(deleted_name_l, reverse=True):
            paras.pop(name_i)

    if len(deleted_text) != 0:
        logger.warning(f"去除人名: {pformat(deleted_text)}")

    return parts


def clean_whitespace(parts: List[Part]) -> List[Part]:
    """
    去除前后空格，注意考虑表格型段落。各种非换行符的白空格压缩为1个正常空格
    """
    pattern = re.compile(r"(?!\n)\s+")
    for part in parts:
        part.title = part.title.strip()
        part.title = pattern.sub(" ", part.title)
        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = para.strip()
            paras[para_i] = pattern.sub(" ", para.strip())

    return parts


def remove_empty_para(parts: List[Part]) -> List[Part]:
    """
    去除空段落，包括纯空的段落，以及全是回车、空格、空的行
    """
    for part in parts:
        deleted_paras = []
        paras = part.paras
        for para_i, para in enumerate(paras):
            if len(para.strip()) == 0:
                deleted_paras.append(para_i)

        for para_index in sorted(deleted_paras, reverse=True):
            paras.pop(para_index)

    return parts


def remove_empty_part(parts: List[Part]) -> List[Part]:
    """
    去除空章节
    """
    deleted_parts = []
    for part_i, part in enumerate(parts):
        if part.is_empty():
            deleted_parts.append(part_i)

    for part_index in sorted(deleted_parts, reverse=True):
        parts.pop(part_index)

    return parts


def remove_drafting_units(parts: List[Part]) -> List[Part]:
    """
    去除文档开头出现的连续起草单位
    """
    drafting_units_pattern = r"(起草|印发|编制|维护|主编|参编)单位[:：]+"
    deleted_drafting_units = []

    for part in parts:
        retained_paras = [
            para for para in part.paras if not re.search(drafting_units_pattern, para)
        ]
        deleted_paras = [
            para for para in part.paras if re.search(drafting_units_pattern, para)
        ]

        deleted_drafting_units.extend(deleted_paras)
        part.paras = retained_paras

    if len(deleted_drafting_units) != 0:
        logger.warning(f"去除起草单位: {deleted_drafting_units}")

    return parts


def remove_useless_unicode_char(parts: List[Part]) -> List[Part]:
    """
    按照unicode区域去除文档出现的无用字符
    c0 control，保留'\t' '\n'
    c1 control
    Latin1 补充，仅删除不换行空格（NO-BREAK SPACE）和软连字符（SOFT HYPHEN）
    无用字符超过一定比例的段落，整段去除
    参考：
    1. https://www.cnblogs.com/IllidanStormrage/articles/16593974.html
    2. https://www.w3schools.com/charsets/ref_html_utf8.asp
    3. https://unicode.org/charts/
    """
    # ILLEGAL_CHARACTER_RE = re.compile(
    #     r'[【】『』「」﹃﹄〔〕…—～﹏￥∞¥@#﹟∀∃∕∗∙√×÷±≈≠≤≥$^&*{}+~/=<>{°′↑↓→←△℃€¥₽$А-Яа-я﹤﹨ˆ˜﹍﹎+=<­­=ˇ~﹉﹊︻︶︸﹀︺︾ˉ﹂﹄︼ ↥↦↧↨➫➬➩➪➭➮➯➱↩↪↫↬↭↮↯↰↱↲↳↴↵↶↷↸↹↺↻↼↽↾↿⇀⇁⇂⇃⇄⇅⇆⇇⇈⇉⇊⇋⇌⇍⇎⇏⇐⇑⇒⇓⇔⇕⇖⇗⇘⇙⇚⇛⇜⇝⇞⇟⇠⇡⇢⇣⇤⇥⇦⇧⇨⇩⇪➟➡➢➣➤➥➦➧➨➚➘➙➛➜➝➞➸♐➲➳⏎➴➵➶➷➸➹➺➻➼➽←↑→↓↔↕↖↗↘↙↚↛↜↝↞↟↠↡↢↣↤╒╓╔╕╖╗╘╙╚╛╜╝╞╟╠╡╢╣╤╥╦╧╨╩╪╫╬≂≃≄≅≆≇≈≉≊≋≌≍≎≏≐≑≒≓≔≕≖≗≘≙≚≛≜≝≞≟≠≡≢≣≤≥≦≧≨≩⊰⊱⋛⋚]'
    # )

    c0_control = r"[\u0000-\u0008\u000B-\u001F\u007F]"

    # 0080-00FF：C1控制符及拉丁文补充
    c1_control = r"[\u0080-\u009F]"
    # 负向前瞻
    latin1_supplement = r"(?![¢£¤¥©¬®°±²³µ·¼½¾×÷])[\u00A0-\u00FF]"

    # 0100-017F：拉丁文扩展-A (Latin Extended-A)
    latin_extendedA = r"[\u0100-\u017F]"

    # 0180-024F：拉丁文扩展-B (Latin Extended-B)
    latin_extendedB = r"[\u0180-\u024F]"

    others1 = r"[\u0250-\u036F]"

    # 0370-03FF：希腊文及科普特文 (Greek and Coptic)
    # 保留大小写letter
    greek_coptic = r"(?![\u0391-\u03A9\u03B1-\u03C9])[\u0370-\u03FF]"

    # 0400-04FF：Cyrillic Basic
    # 0500-052F：Cyrillic Supplement
    cyrillic = r"[\u0400-\u052F]"
    others2 = r"[\u0530-\u1FFF]"

    # 2000-206F：常用标点 (General Punctuation)
    # 2070-209F：上标及下标 (Superscripts and Subscripts)
    # 20A0-20CF：货币符号 (Currency Symbols)

    # 20D0-20FF：组合用记号 (Combining Diacritics Marks for Symbols)
    cdms = r"[\u20D0-\u20FF]"

    # 2100-214F：字母式符号 (Letterlike Symbols)
    # 2150-218F：数字形式 (Number Form)
    # 2190-21FF：箭头 (Arrows)
    # 2200-22FF：数学运算符 (Mathematical Operator)

    # 2300-23FF：杂项工业符号 (Miscellaneous Technical), 2400-243F：控制图片 (Control Pictures),
    # 2440-245F：光学识别符 (Optical Character Recognition),
    others3 = r"[\u2300-\u245F]"

    # 2460-24FF：封闭式字母数字 (Enclosed Alphanumerics)

    # 2500-257F：制表符 (Box Drawing)
    box_drawings = r"[\u2500-\u257F]"

    # 2580-259F：方块元素 (Block Element)
    block_elements = r"[\u2580-\u259F]"

    # 25A0-25FF：几何图形 (Geometric Shapes)
    geometric_shapes = r"[\u25A2-\u25CE\u25D0\u25FF]"

    # 2600-26FF：杂项符号 (Miscellaneous Symbols)
    misc_symbols = r"[\u2600-\u2665\u2667-\u26FF]"

    # 2700-27BF：印刷符号 (Dingbats)
    dingbats = r"[\u2700-\u2775\u2794-\u27BF]"

    # 加入特殊字符 •
    cjk_symbols_punctuation = r'[【】•]'
    # 去除编码失败的字符，\uFFFD，及基本多文种平面私有使用区域（Private Use Area-A）：U+E000 到 U+F8FF
    garbage_char = r"[\uFFFD\uE000-\uF8FF]"
    pattern = re.compile(
        f"{c0_control}|{c1_control}|{latin1_supplement}|{latin_extendedA}|{latin_extendedB}|{others1}|"
        f"{greek_coptic}|{cyrillic}|{others2}|"
        f"{cdms}|{others3}|{box_drawings}|{block_elements}|{geometric_shapes}|"
        f"{misc_symbols}|{dingbats}|{cjk_symbols_punctuation}|"
        f"{garbage_char}"
    )
    para_len_threshold = 10
    discard_threshold = 0.5

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)
        if (
            len(title) > para_len_threshold
            and len(part.title) / len(title) < discard_threshold
        ):
            part.title = ""

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        deleted_paras_index = []
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)
            if (
                len(para) > para_len_threshold
                and len(paras[para_i]) / len(para) < discard_threshold
            ):
                deleted_paras_index.append(para_i)

            if pattern.search(para):
                pattern_text.append(para[0:100])

        for para_i in sorted(deleted_paras_index, reverse=True):
            paras.pop(para_i)

    if len(pattern_text) != 0:
        logger.warning(
            f"去除无用字符涉及的段落{len(pattern_text)}个: {pformat(pattern_text)}"
        )

    return parts




def remove_continuous_underline(parts: List[Part]):
    """
    去除文档中出现的连续出现3个及以上的下划线
    """
    pattern = re.compile(r"_{3,}")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除连续下划线，上下文: {pattern_text}")

    return parts


def convert_ellipsis(parts: List[Part]):
    """
    英文省略号，3个及以上'...'替换为单个英文句号'.'
    中文省略号，多个'…'(\u2026)替换为中文句号'。'
    """

    def repl(match):
        if match.group(1):
            return r"."
        if match.group(2):
            return r"。"

    pattern = re.compile(r"(\.{3,})|(…+)")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub(repl, title)
        part.title = re.sub(r"。{2,}", "。", part.title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub(repl, para)
            paras[para_i] = re.sub(r"。{2,}", "。", paras[para_i])

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除连续省略号，上下文: {pformat(pattern_text)}")

    return parts


def remove_special_placeholders(parts: List[Part]):
    """
    去除文档出现的占位符，疑似word问题
    参考：
    https://answers.microsoft.com/en-us/msoffice/forum/all/my-document-is-showing-page-mergeformat-instead-of/35177d35-91ce-45be-9e63-35934469361c
    """
    pattern = re.compile(r"(MERGEFROMAT 3|MERGEFROMAT3)")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除占位符: {pformat(pattern_text)}")

    return parts


def remove_special_placeholders2(parts: List[Part]):
    """
    去除文档出现的颜色字样，疑似word问题
    """
    pattern = re.compile(r"颜色\s*：\s*黑色\s*（\s*Black\s*）\s*；")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除颜色字样文本: {pformat(pattern_text)}")

    return parts


def remove_html_tag(parts: List[Part]):
    """
    去除html标签
    flags=re.S，支持'.'匹配换行符
    参考：https://www.runoob.com/tags/ref-byfunc.html
    """
    # 基础
    doctype = re.compile(r"<!DOCTYPE.*?>.*")
    html = re.compile(r"<html>.*?</html>", flags=re.S)
    title = re.compile(r"<title>.*?</title>", flags=re.S)
    body = re.compile(r"<body>.*?</body>", flags=re.S)
    h16 = re.compile(r"<h[1-6]>.*?</h[1-6]>", flags=re.S)
    p = re.compile(r"<p>.*?</p>", flags=re.S)
    br = re.compile(r"<br>")
    hr = re.compile(r"<hr>")
    zhushi = re.compile(r"<!--.*?-->", flags=re.S)

    # 格式
    acronym = re.compile(r"<acronym.*?>.*?</acronym>", flags=re.S)
    abbr = re.compile(r"<abbr.*?>.*?</abbr>", flags=re.S)
    address = re.compile(r"<address>.*?</address>", flags=re.S)
    b = re.compile(r"<b>.*?</b>", flags=re.S)
    bdi = re.compile(r"<bdi>.*?</bdi>", flags=re.S)
    bdo = re.compile(r"<bdo.*?>.*?</bdo>", flags=re.S)
    big = re.compile(r"<big>.*?</big>", flags=re.S)
    blockquote = re.compile(r"<blockquote.*?>.*?</blockquote>", flags=re.S)
    center = re.compile(r"<center>.*?</center>", flags=re.S)
    cite = re.compile(r"<cite>.*?</cite>", flags=re.S)
    code = re.compile(r"<code>.*?</code>", flags=re.S)
    del_ = re.compile(r"<del>.*?</del>", flags=re.S)
    dfn = re.compile(r"<dfn>.*?</dfn>", flags=re.S)
    em = re.compile(r"<em>.*?</em>", flags=re.S)
    font = re.compile(r"<font.*?>.*?</font>", flags=re.S)
    i = re.compile(r"<i>.*?</i>", flags=re.S)
    ins = re.compile(r"<ins>.*?</ins>", flags=re.S)
    kbd = re.compile(r"<kbd>.*?</kbd>", flags=re.S)
    mark = re.compile(r"<mark>.*?</mark>", flags=re.S)
    meter = re.compile(r"<meter.*?>.*?</meter>", flags=re.S)
    pre = re.compile(r"<pre>.*?</pre>", flags=re.S)
    progress = re.compile(r"<progress.*?>.*?</progress>", flags=re.S)
    q = re.compile(r"<q>.*?</q>", flags=re.S)
    rp = re.compile(r"<rp>.*?</rp>", flags=re.S)
    rt = re.compile(r"<rt>.*?</rt>", flags=re.S)
    ruby = re.compile(r"<ruby>.*?</ruby>", flags=re.S)
    s = re.compile(r"<s>.*?</s>", flags=re.S)
    samp = re.compile(r"<samp>.*?</samp>", flags=re.S)
    small = re.compile(r"<small>.*?</small>", flags=re.S)
    strike = re.compile(r"<strike>.*?</strike>", flags=re.S)
    strong = re.compile(r"<strong>.*?</strong>", flags=re.S)
    sub = re.compile(r"<sub>.*?</sub>", flags=re.S)
    sup = re.compile(r"<sup>.*?</sup>", flags=re.S)
    time = re.compile(r"<time>.*?</time>", flags=re.S)
    tt = re.compile(r"<tt>.*?</tt>", flags=re.S)
    u = re.compile(r"<u>.*?</u>", flags=re.S)
    var = re.compile(r"<var>.*?</var>", flags=re.S)
    wbr = re.compile(r"<wbr>", flags=re.S)

    # 表单
    form = re.compile(r"<form.*?>.*?</form>", flags=re.S)
    input_ = re.compile(r"<input.*?>")
    textarea = re.compile(r"<textarea.*?>.*?</textarea>", flags=re.S)
    button = re.compile(r"<button.*?>.*?</button>", flags=re.S)
    select = re.compile(r"<select>.*?</select>", flags=re.S)
    optgroup = re.compile(r"<optgroup.*?>.*?</optgroup>", flags=re.S)
    option = re.compile(r"<option.*?>.*?</option>", flags=re.S)
    label = re.compile(r"<label.*?>.*?</label>", flags=re.S)
    fieldset = re.compile(r"<fieldset>.*?</fieldset>", flags=re.S)
    legend = re.compile(r"<legend>.*?</legend>", flags=re.S)
    datalist = re.compile(r"<datalist.*?>.*?</datalist>", flags=re.S)
    keygen = re.compile(r"<keygen.*?>", flags=re.S)
    output_ = re.compile(r"<output.*?s>.*?</output>", flags=re.S)

    # 框架
    frame = re.compile(r"<frame.*?>")
    frameset = re.compile(r"<frameset.*?>.*?</frameset>", flags=re.S)
    noframes = re.compile(r"<noframes>.*?</noframes>", flags=re.S)
    iframe = re.compile(r"<iframe.*?>.*?</iframe>", flags=re.S)

    # 图像
    # 排除自己添加的图片标签，形如<img src="image/123.jpg">
    img = re.compile(r'<img(?!\s+src="image/[^"]*"\s*>)[^>]*>')
    map_ = re.compile(r"<map.*?>.*?</map>", flags=re.S)
    area = re.compile(r"<area.*?>", flags=re.S)
    canvas = re.compile(r"<canvas.*?>.*?</canvas>", flags=re.S)
    figcaption = re.compile(r"<figcaption>.*?</figcaption>", flags=re.S)
    figure = re.compile(r"<figure>.*?</figure>", flags=re.S)

    # Audio/Video
    audio = re.compile(r"<audio.*?>.*?</audio>", flags=re.S)
    source = re.compile(r"<source.*?>", flags=re.S)
    track = re.compile(r"<track.*?>", flags=re.S)
    video = re.compile(r"<video.*?>.*?</video>", flags=re.S)

    # 链接
    # 匹配<a href="...">...</a>或<ahref="...">...</a>
    ahref = re.compile(r'<a\s?href="[^"]*">.*?</a>', flags=re.S)
    link = re.compile(r"<link.*?>")
    main = re.compile(r"<main>.*?</main>", flags=re.S)
    nav = re.compile(r"<nav>.*?</nav>", flags=re.S)

    # 列表
    ul = re.compile(r"<ul>.*?</ul>", flags=re.S)
    ol = re.compile(r"<ol>.*?</ol>", flags=re.S)
    li = re.compile(r"<li>.*?</li>", flags=re.S)
    dir_ = re.compile(r"<dir>.*?</dir>", flags=re.S)
    dl = re.compile(r"<dl>.*?</dl>", flags=re.S)
    dt = re.compile(r"<dt>.*?</dt>", flags=re.S)
    dd = re.compile(r"<dd>.*?</dd>", flags=re.S)
    menu = re.compile(r"<menu.*?>.*?</menu>", flags=re.S)
    command = re.compile(r"<command.*?>.*?</command>", flags=re.S)

    # 表格
    table = re.compile(r"<table.*?>.*?</table>", flags=re.S)
    caption = re.compile(r"<caption>.*?</caption>", flags=re.S)
    th = re.compile(r"<th>.*?</th>", flags=re.S)
    tr = re.compile(r"<tr>.*?</tr>", flags=re.S)
    td = re.compile(r"<td>.*?</td>", flags=re.S)
    thead = re.compile(r"<thead>.*?</thead>", flags=re.S)
    tbody = re.compile(r"<tbody>.*?</tbody>", flags=re.S)
    tfoot = re.compile(r"<tfoot>.*?</tfoot>", flags=re.S)
    col = re.compile(r"<col.*?>")
    colgroup = re.compile(r"<colgroup>.*?</colgroup>", flags=re.S)

    # 样式/节
    style = re.compile(r"<style.*?>.*?</style>", flags=re.S)
    div = re.compile(r"<div.*?>.*?</div>", flags=re.S)
    span = re.compile(r"<span.*?>.*?</span>", flags=re.S)
    header = re.compile(r"<header>.*?</header>", flags=re.S)
    footer = re.compile(r"<footer>.*?</footer>", flags=re.S)
    section = re.compile(r"<section>.*?</section>", flags=re.S)
    article = re.compile(r"<article>.*?</article>", flags=re.S)
    aside = re.compile(r"<aside>.*?</aside>", flags=re.S)
    details = re.compile(r"<details>.*?</details>", flags=re.S)
    dialog = re.compile(r"<dialog.*?>.*?</dialog>", flags=re.S)
    summary = re.compile(r"<summary>.*?</summary>", flags=re.S)

    # 元信息
    head = re.compile(r"<head>.*?</head>", flags=re.S)
    meta = re.compile(r"<meta.*?>", flags=re.S)
    base = re.compile(r"<base.*?>", flags=re.S)
    basefont = re.compile(r"<basefont.*?>", flags=re.S)

    # 程序
    script = re.compile(r"<script>.*?</script>", flags=re.S)
    noscript = re.compile(r"<noscript>.*?</noscript>", flags=re.S)
    applet = re.compile(r"<applet.*?>.*?</applet>", flags=re.S)
    embed = re.compile(r"<embed.*?>")
    object_ = re.compile(r"<object.*?>.*?</object>", flags=re.S)
    param = re.compile(r"<param.*?>")

    nbsp = re.compile(r"&nbsp[;；]")

    regex_list = [
        # 基础
        doctype, html, title, body, h16, p, br, hr, zhushi,

        # 格式
        acronym, abbr, address, b, bdi, bdo, big, blockquote, center, cite, code, del_, dfn, em, font, i, ins, kbd,
        mark, meter, pre, progress, q, rp, rt, ruby, s, samp, small, strike, strong, sub, sup, time, tt, u, var, wbr,

        # 表单
        form, input_, textarea, button, select, optgroup, option, label, fieldset, legend, datalist, keygen, output_,

        # 框架
        frame, frameset, noframes, iframe,

        # 图像
        img, map_, area, canvas, figcaption, figure,

        # Audio / Video
        audio, source, track, video,

        # 链接
        ahref, link, main, nav,

        # 列表
        ul, ol, li, dir_, dl, dt, dd, menu, command,

        # 表格
        table, caption, th, tr, td, thead, tbody, tfoot, col, colgroup,

        # 样式/节
        style, div, span, header, footer, section, article, aside, details, dialog, summary,

        # 元信息
        head, meta, base, basefont,

        # 程序
        script, noscript, applet, embed, object_, param,

        nbsp,
    ]

    replace_html = set()
    for part in parts:
        for regex in regex_list:
            matches = regex.findall(part.title)
            replace_html = replace_html | set(matches)
            part.title = regex.sub("", part.title)

        for para_i, para in enumerate(part.paras):
            for regex in regex_list:
                matches = regex.findall(para)
                replace_html = replace_html | set(matches)
                part.paras[para_i] = regex.sub("", part.paras[para_i])

    if len(replace_html) != 0:
        logger.warning(f"替换html标签的内容: {pformat(replace_html)}")

    return parts


def remove_url(parts: List[Part]):
    """
    去除URLs
    1.字母数字字符：
        大写和小写字母（A-Z, a-z）
        数字（0-9）
    2.特殊字符：
        英文句号（.）
        英文冒号（:）
        斜杠（/），用于路径分隔
        问号（?），用于分隔路径和查询参数
        井号（#），用于指定锚点
        连字符（-）
        下划线（_）
        波浪线（~），在某些情况下用于路径
    3.用于查询参数的字符：
        英文和号（&），用于分隔查询参数
        等号（=），用于分隔参数名和参数值
        加号（+），在查询参数中用于空格的编码
        百分号（%），用于URL编码，如 %20 表示空格
    4.URL编码的字符：
        非ASCII字符和其他特殊字符通常通过URL编码（百分比编码）来表示，例如 %C3%A9 表示UTF-8编码的字符“é”
    """
    pattern = re.compile(r'https?://[a-zA-Z0-9.:/?#\-_~&=+%]+|www\.[a-zA-Z0-9.:/?#\-_~&=+%]+')

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub("", para)

            if pattern.search(para):
                pattern_text.append(para[0:100])

    if len(pattern_text) != 0:
        logger.warning(f"去除以下文本中的URLs: {pformat(pattern_text)}")

    return parts


def remove_trader_information(parts: List[Part]):
    """
    去除成交人联系方式
    """

    transaction = re.compile(r"成交人联系方式[：:]+.*")
    submitter = []

    for part in parts:
        for para_i, para in enumerate(part.paras):
            part.paras[para_i] = transaction.sub("", para)

            if transaction.search(para):
                submitter.append(para)

    if len(submitter) != 0:
        logger.warning(f"去除成交人联系方式后面无用信息: {pformat(submitter)}")

    return parts


def remove_low_quality_table(parts: List[Part]) -> List[Part]:
    """
    去除表格，考虑到分页表格，正则表达式仅匹配形如'|...|'，不匹配表头'|---|'
    1、目前删除去除 '|'和blank后，长度低于50的表格
    """
    # r'(^\|(.*)\|){2,}'，格式损坏的表格，缺失换行符，形如|...||...||...|
    pattern = re.compile(r'^\|(.*)\|\n')
    pattern_blank_l = re.compile(r"[\|\-\s]")  # 匹配 `| -` 和空白字符

    pattern_text = []
    for part in parts:
        paras = part.paras
        deleted_paras_index = []
        for para_i, para in enumerate(paras):
            if pattern.search(para):
                # 仅删除长度小于50的表格
                table_length = len(pattern_blank_l.sub('', para))
                if table_length <= 50:
                    deleted_paras_index.append(para_i)
                    pattern_text.append(para[0:100])

        for para_index in sorted(deleted_paras_index, reverse=True):
            paras.pop(para_index)

    if len(pattern_text) != 0:
        logger.warning(f"去除{len(pattern_text)}个表格: {pformat(pattern_text)}")

    return parts


def remove_image_table_caption(parts: List[Part]) -> List[Part]:
    """
    去除图片和表格的题注
    """
    image_caption = r"^图\s*[一二三四五六七八九十\dA-Za-zⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*([.-]\s*[\dA-Za-zⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*)*\s*.*$"
    table_caption = r"^表\s*[一二三四五六七八九十\dA-Za-zⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*([.-]\s*[\dA-Za-zⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\s*)*\s*.*$"
    pattern = re.compile(f"{image_caption}|{table_caption}")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub("", title)

        if pattern.search(title):
            pattern_text.append(title[0:100])

        paras = part.paras
        deleted_paras_index = []
        for para_i, para in enumerate(paras):
            if pattern.search(para):
                deleted_paras_index.append(para_i)
                pattern_text.append(para[0:100])

        for para_index in sorted(deleted_paras_index, reverse=True):
            paras.pop(para_index)

    if len(pattern_text) != 0:
        logger.warning(f"去除图注及表注: {pformat(pattern_text)}")

    return parts


def remove_accessory(parts: List[Part]) -> List[Part]:
    """
    去除一句话，而非一段话
    去除见附件以及出现见附件无用的语句；去除【标点】****详见***【标点】
    """
    pattern_vide = re.compile(r"[\(\{\[（【][^)\}\]）】]*见附件[^(\{\[（【]*[\)\}\]）】]")
    pattern_f = re.compile(r'[^,，。；：？！、.;:?!]*见附件([1-9一二三四五六七八九]{,2})[^,，。.]*([,，。.])?|[^,，。；：？！、.;:?!]*详见[^,，。.]*([,，。.])?')

    deleted_vides = []
    for part in parts:
        title = part.title
        new_title = pattern_vide.sub("", title)
        new_title = pattern_f.sub("", new_title)
        if new_title != title:
            deleted_vides.append(title)
        part.title = new_title

        paras = part.paras
        # deleted_paras_index = []
        for para_i, para in enumerate(paras):
            if pattern_f.search(para):
                paras[para_i] = pattern_f.sub("", para)
                deleted_vides.append(para[:100])
            elif pattern_vide.search(para):
                paras[para_i] = pattern_vide.sub("", para)
            

        # for para_index in sorted(deleted_paras_index, reverse=True):
        #     paras.pop(para_index)

    if deleted_vides:
        logger.warning(f"去除见附件: {pformat(deleted_vides)}")

    return parts


def split_continuous_en(parts: List[Part]) -> List[Part]:
    """
    对连续英文字母进行分词，加入空格
    先匹配连续10个及以上的连续英文字母，然后判断这个些连续英文字母是否全是小写，如果是，则进行分词。避免对全大写及驼峰式英文进行分词。
    不加入自动清洗流水线，会存在错分词的情况，一旦错分词比较难纠正，建议和日志对比起来查看分词是否正确
    """

    def repl(match):
        res = re.search(r"[a-z]{10,}", match.group(0))
        if res and res.start() == 0 and res.end() == len(match.group(0)):
            words = wordninja.split(match.group(0))
            words = " ".join(words)
            pattern_text.append(f"{match.group(0)} -> {words}")
        else:
            words = match.group(0)
        return words

    pattern = re.compile(r"[a-zA-Z]{10,}")

    pattern_text = []
    for part in parts:
        title = part.title
        part.title = pattern.sub(repl, title)

        paras = part.paras
        for para_i, para in enumerate(paras):
            paras[para_i] = pattern.sub(repl, para)

    if len(pattern_text) != 0:
        logger.warning(f"连续英文字母分词: {pformat(pattern_text)}")

    return parts


def remove_mailbox(parts: List[Part]) -> List[Part]:
    """
    去除邮箱
    """
    email_regex = re.compile(
        r"电子信箱[:：]|电子邮箱[:：]|邮件[:：]|邮 箱[:：]|邮箱[:：][a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|[（(【［\[〔｛{][^）)】］\]〕｝}]*[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}[^）)】］\]〕｝}]*[）)】］\]〕｝}]"
    )

    deleted_emails = []
    for part in parts:
        title = part.title
        new_title = email_regex.sub("", title)
        if new_title != title:
            deleted_emails.append(title)
        part.title = new_title

        paras = part.paras
        modified_paras_index = []
        for para_i, para in enumerate(paras):
            if email_regex.search(para):
                modified_paras_index.append(para_i)
                deleted_emails.append(para[:100])

        for para_index in sorted(modified_paras_index, reverse=True):
            paras.pop(para_index)

    if deleted_emails:
        logger.warning(f'去除邮箱: {pformat(deleted_emails)}')

    return parts


def reorg_title_content(parts: List[Part]) -> List[Part]:
    """
    只针对标题为：第n条+空格+content -> [title: 第n条, content: title_content+para_content]
    """
    pattern = re.compile(r"第[\d一二三四五六七八九十]{1,3}条\s")

    for part_i, part in enumerate(parts):
        title = part.title
        pattern_match = pattern.search(title)
        if pattern_match:
            _, end = pattern_match.span()
            parts[part_i].title = title[:end].strip()
            parts[part_i].paras.insert(0, title[end:])
    
    return parts


@calculate_time
def high_quality_process(
    parts: List[Part],
    high_quality_process_list: Optional[List] = FULL_PROCESS_LIST,
) -> List[Part]:
    """
    根据质检标准文档，变成高质量语料，成段、成章之后
    先根据各种规则进行去除、转换，然后清理白空格->确保中英文空格正确->去除空段落和空章节
    """
    if not high_quality_process_list:
        high_quality_process_list = []

    # 去除低质表格
    if 'remove_low_quality_table' in high_quality_process_list:
        parts = remove_low_quality_table(parts)

    # m上标替换
    if 'convert_m_number_superscript' in high_quality_process_list:
        parts = convert_m_number_superscript(parts)

    # 去除被下划线包围的文字
    if 'remove_surrounded_by_underline' in high_quality_process_list:
        parts = remove_surrounded_by_underline(parts)

    # 无用内容清洗
    # 去除图注及表注
    if 'remove_image_table_caption' in high_quality_process_list:
        parts = remove_image_table_caption(parts)

    # 去除见附件
    if 'remove_accessory' in high_quality_process_list:
        parts = remove_accessory(parts)

    # 去除引用文字
    if 'remove_quoted_text' in high_quality_process_list:
        parts = remove_quoted_text(parts)

    # 去除HTML标签
    if 'remove_html_tag' in high_quality_process_list:
        parts = remove_html_tag(parts)

    # 去除URL内容
    if 'remove_url' in high_quality_process_list:
        parts = remove_url(parts)

    # 冗余内容清洗
    # 去除10次以上重复中英文字符
    if 'remove_duplicate_ch_en_num_ten' in high_quality_process_list:
        parts = remove_duplicate_ch_en_num_ten(parts)

    # 替换3次以上重复汉字
    if 'replace_duplicate_ch' in high_quality_process_list:
        parts = replace_duplicate_ch(parts)

    # 去除重复段落
    if 'remove_duplicate_paragraph' in high_quality_process_list:
        parts = remove_duplicate_paragraph(parts)

    # 去除省略号
    if 'convert_ellipsis' in high_quality_process_list:
        parts = convert_ellipsis(parts)

    # 低质内容清洗
    # 去除无用字符
    if 'remove_useless_unicode_char' in high_quality_process_list:
        parts = remove_useless_unicode_char(parts)

    # 去除文本中的占位符
    if 'remove_special_placeholders' in high_quality_process_list:
        parts = remove_special_placeholders(parts)

    # 去除文本中的占位符2
    if 'remove_special_placeholders2' in high_quality_process_list:
        parts = remove_special_placeholders2(parts)

    # 去除长下划线
    if 'remove_continuous_underline' in high_quality_process_list:
        parts = remove_continuous_underline(parts)

    # 脱敏清洗
    # 去除邮箱
    if 'remove_mailbox' in high_quality_process_list:
        parts = remove_mailbox(parts)

    # 去除人名
    if 'remove_name_paras' in high_quality_process_list:
        parts = remove_name_paras(parts)

    # 去除单位名
    if 'remove_drafting_units' in high_quality_process_list:
        parts = remove_drafting_units(parts)

    # 去除电话号码
    if 'remove_phone_number' in high_quality_process_list:
        parts = remove_phone_number(parts)

    # 去除成交联系人
    if 'remove_trader_information' in high_quality_process_list:
        parts = remove_trader_information(parts)

    # 格式规范
    # 标题内容转换为标题+内容
    if 'reorg_title_content' in high_quality_process_list:
        parts = reorg_title_content(parts)

    # 清理空格
    if 'clean_whitespace' in high_quality_process_list:
        parts = clean_whitespace(parts)

    # 去除中文间的空格
    if 'remove_space_in_ch' in high_quality_process_list:
        parts = remove_space_in_ch(parts)

    # 插入中文和英文间的空格
    if 'insert_space_between_ch_en' in high_quality_process_list:
        parts = insert_space_between_ch_en(parts)

    # 插入连续英文字母间的单词空格
    if 'split_continuous_en' in high_quality_process_list:
        parts = split_continuous_en(parts)

    # 清除空段落
    parts = remove_empty_para(parts)

    # 清除空章节
    parts = remove_empty_part(parts)

    return parts



