import re
from typing import List, Dict, Set
from collections import Counter
from pprint import pformat
import difflib

from .element import Page
from app.core.logger import logger
from .utils import calculate_time


def convert_whitespace(text):
    """
    将多个白空格转为一个正常空格，保留本身蕴含的空格信息。
    经测试r'\s+'可以匹配全角空格符0x3000
    """
    return re.sub(r'\s+', ' ', text)


def remove_garbage_char(text: str) -> str:
    """
    去除编码失败的字符，\ufffd，make_escape in pymupdf/__init__.py
    基本多文种平面私有使用区域（Private Use Area-A）：U+E000 到 U+F8FF
    Unicode代理对字符：U+D800 到 U+DFFF（这些字符无法用UTF-8编码）
    """
    # 包含α、β、γ等希腊字符和特殊字符
    # return re.sub(r'[\u3000\u0370-\u03FF\u1F00-\u1FFF\uE000-\uF8FF\uF0000-\uFFFFF\u100000-\u10FFFF]', '', text)
    # return re.sub(r'[\u0370-\u03FF\u1F00-\u1FFF\uE000-\uF8FF\uF0000-\uFFFFF\u100000-\u10FFFF]', '', text)
    # re.sub(r'[\u0370-\u03FF\u1F00-\u1FFF\uE000-\uF8FF]', '', text)

    # 添加Unicode代理对字符范围 U+D800-U+DFFF 到过滤模式中
    # 这些字符在UTF-16中用于表示超出基本多文种平面的字符，但在UTF-8中无法直接编码
    special_pattern = re.compile(r'[\uFFFD\uD800-\uDFFF\uE000-\uF8FF]')
    return special_pattern.sub('', text)

def remove_empty_line(pages: List[Page]) -> List[Page]:
    """
    去除全是回车、空格、空的行，仅对text型行，图片占位行text也为空
    """
    for page in pages:
        deleted_lines = []
        for line_i, line in enumerate(page.lines):
            if line.type == 'text' and len(line.text.strip()) == 0:
                deleted_lines.append(line_i)

        for line_index in sorted(deleted_lines, reverse=True):
            page.lines.pop(line_index)

    return pages


def remove_formula_line(pages: List[Page]) -> List[Page]:
    """
    是否需要考虑含有公式的表格？
    """
    deleted_texts = []
    for page in pages:
        deleted_lines = []
        for line_i, line in enumerate(page.lines):
            if line.type == 'text':
                deleted_lines.append(line_i)

        for line_index in sorted(deleted_lines, reverse=True):
            deleted_texts.append(page.lines[line_index].text)
            page.lines.pop(line_index)

    logger.warning(f'去除公式行: {deleted_texts}')

    return pages


@calculate_time
def remove_header_footer_line(pages: List[Page]) -> List[Page]:
    """
    页眉：
        得到页眉候选集，然后根据规则判定是否为页眉
    页脚：
        处于页面后20%，纯数字或罗马数字或第X页
    """

    def keep_minimal_substrings(substring_dict: Dict[str, int]) -> Dict[str, int]:
        """
        进一步精炼子串字典，移除那些包含了字典中其他键的键。
        目的是保留不互相包含的基础子串。
        例如：输入 {"人工智能的发展":4, "人工智能": 7}, 输出 {"人工智能": 7}

        Args:
            substring_dict: 经过初步精炼的子串字典。
        Returns:
            只包含最小（不包含其他键）子串的字典。
        """
        if not substring_dict:
            return {}

        keys_list = list(substring_dict.keys())
        keys_to_remove: Set[str] = set()
        num_keys = len(keys_list)

        # 比较所有键对
        for i in range(num_keys):
            key1 = keys_list[i]
            # 如果 key1 已被标记移除，则跳过
            if key1 in keys_to_remove:
                continue

            for j in range(num_keys):
                # 不与自身比较
                if i == j:
                    continue

                key2 = keys_list[j]
                # 如果 key2 已被标记移除，则跳过
                if key2 in keys_to_remove:
                    continue

                # 关键逻辑：如果 key1 包含了 key2 (并且它们不是同一个键)
                # 则标记 key1 (较长的那个) 以供移除。
                # 这个检查会在循环中覆盖所有方向的包含关系。
                if key1 != key2 and key2 in key1:
                    keys_to_remove.add(key1)
                    # 一旦 key1 被标记为移除（因为它包含了 key2），
                    # 就没必要再用 key1 去和其他键比较是否包含它们了。
                    break

        # 返回未被标记移除的键值对
        return {k: v for k, v in substring_dict.items() if k not in keys_to_remove}

    def refine_substrings_prioritized(substring_dict: Dict[str, int]) -> Dict[str, int]:
        """
        根据计数（优先）和长度（次优先）精炼子串字典。
        移除那些是更高优先级（更高计数，或同计数但更长）键的子串的键。
        
        Args:
            substring_dict: 待精炼的子串到计数的字典。
        Returns:
            精炼后的字典。
        """
        if not substring_dict:
            return {}

        # 获取所有键的列表
        keys_list = list(substring_dict.keys())
        num_keys = len(keys_list)
        keys_to_remove: Set[str] = set()

        # 两两比较所有键
        for i in range(num_keys):
            key1 = keys_list[i]
            # 如果 key1 已经被标记为移除，则跳过后续比较
            if key1 in keys_to_remove:
                continue
            count1 = substring_dict[key1]
            len1 = len(key1)

            for j in range(num_keys):
                # 不和自身比较
                if i == j:
                    continue

                key2 = keys_list[j]
                # 如果 key2 已经被标记为移除，则跳过这次比较
                if key2 in keys_to_remove:
                    continue
                count2 = substring_dict[key2]
                len2 = len(key2)

                # 检查子串关系
                if key1 in key2:  # key1 是 key2 的子串
                    # 比较优先级：计数优先，长度次优先
                    if count1 < count2:
                        # key2 计数更高，移除 key1
                        keys_to_remove.add(key1)
                        break # key1 已被标记，无需再与其他键比较
                    elif count1 == count2 and len1 < len2:
                        # 计数相同，key2 更长，移除 key1
                        keys_to_remove.add(key1)
                        break # key1 已被标记
                elif key2 in key1: # key2 是 key1 的子串
                    # 比较优先级
                    if count2 < count1:
                        # key1 计数更高，移除 key2
                        keys_to_remove.add(key2)
                        # 继续检查 key1 是否需要被其他键移除
                    elif count2 == count1 and len2 < len1:
                        # 计数相同，key1 更长，移除 key2
                        keys_to_remove.add(key2)
                        # 继续检查 key1 是否需要被其他键移除

        # 构建最终结果字典
        return {k: v for k, v in substring_dict.items() if k not in keys_to_remove}

    @calculate_time
    def find_common_substrings_optimized(header_counter: Counter, min_total_count: int = 2, min_len: int = 5) -> Dict[str, int]:
        """
        使用倒排索引方法高效查找headers中的公共子串 (优化版 - v2)。
        移除了优先保留长子串的精炼步骤，以确保核心模式（如 'xxx论文/期刊'）不被移除。

        Args:
            header_counter (Counter): 唯一header字符串到其计数的 Counter 对象。
            min_total_count (int): 子串所需的最小总加权计数。
            min_len (int): 子串的最小长度。

        Returns:
            dict: 满足条件的公共子串到其总加权计数的字典。
        """
        unique_headers = list(header_counter.keys())
        if not unique_headers:
            return {}

        substring_to_header_indices: Dict[str, Set[int]] = {}

        # 1. 高效构建倒排索引
        for i, header in enumerate(unique_headers):
            if len(header) < min_len:
                continue
            header_substrings: Set[str] = set()
            for sub_len in range(min_len, len(header) + 1):
                for start_index in range(len(header) - sub_len + 1):
                    header_substrings.add(header[start_index : start_index + sub_len])
            for substring in header_substrings:
                if substring not in substring_to_header_indices:
                    substring_to_header_indices[substring] = set()
                substring_to_header_indices[substring].add(i)

        # 2. 计算加权计数并进行初步过滤
        common_substrings_weighted: Dict[str, int] = {}
        for substring, header_indices in substring_to_header_indices.items():
            total_count = sum(header_counter[unique_headers[idx]] for idx in header_indices)
            if total_count >= min_total_count:
                common_substrings_weighted[substring] = total_count

        if not common_substrings_weighted:
            return {}
        # 获取各个长度互不包含的公共子串
        refine_substrings = refine_substrings_prioritized(common_substrings_weighted)
        # 获取互不包含的子串
        final_substrings = keep_minimal_substrings(refine_substrings)

        return final_substrings

    # 不考虑单页文档的页眉页脚
    if len(pages) <= 1:
        return pages

    y_threshold = 0.1       # 判定候选页眉的条件之一：候选页眉的box的顶部应该是在整个页面高度的前20%
    # freq_threshold = 0.8 if len(pages) < 10 else 0.7 if len(pages) < 15 else 0.6 if len(pages) < 20 else 0.5    # 根据页面数量动态调整频率阈值
    freq_threshold = 0.8

    # 收集候选页眉
    page_header_string = None
    page_header_list = []
    deleted_header = []
    for page_i, page in enumerate(pages):
        if len(page.lines) != 0 \
            and page.lines[0].type != 'table' and page.lines[0].type != 'image' \
                and page.lines[0].top < page.bbox[3] * y_threshold \
                    and len(page.lines[0].text) < 50 \
                        and not re.search(r'^[。.,、|，]|[。.,、|，]$', page.lines[0].text):
            page_header_list.append(page.lines[0].text)

    # 页眉是非页码的情况
    if len(page_header_list) != 0:
        page_header_list = [
            page_header_i.replace(' ', '') 
            for page_header_i in page_header_list 
            if ("......" not in page_header_i) and ('······' not in page_header_i) and ('……' not in page_header_i)
        ]
        page_header_counter = Counter(page_header_list)
        max_substring, max_count = page_header_counter.most_common(1)[0]
        max_substring_condition2 = {key:value for key, value in page_header_counter.items() if value > 2 and len(key) > 4}
        # 情况1：候选页眉中的某一个字符串出现频率占据总页面的80%以上
        # - 适用情况：80%以上的页面都存在同一个页眉
        # - 比如"xxx论文/期刊"
        if max_count / len(pages) > freq_threshold and max_substring != "|":
            page_header_string = max_substring
            if page_header_string:
                for page in pages:
                    if page.lines:
                        if page_header_string in page.lines[0].text.replace(' ', ''):
                            deleted_header.append(page.lines[0].text)
                            page.lines.pop(0)
        # 情况2：候选页眉中的某几个字符串（出现2次以上的字符串且字符串长度>4）出现频率占据总页面的80%以上
        # - 适用情况：并非只有一种页眉，可能多种情况交替出现
        # - 比如：在一本书籍中，前10页是"第一章 xxx", 再20页是"第二章 xxx"...
        # - 再如：在一些期刊或者论文中，上一页的页眉是"xxx期刊", 下一页是页眉是"该论文的标题或者作者等信息", 二者交替出现
        elif sum(max_substring_condition2.values()) / len(pages) > freq_threshold:
            for page in pages:
                if page.lines:
                    if any([
                            substring for substring in max_substring_condition2.keys() 
                            if substring in page.lines[0].text.replace(' ', '')
                    ]):
                        deleted_header.append(page.lines[0].text)
                        page.lines.pop(0)
        # 情况3：候选页眉中的存在一个或多个公共子串的出现频率占据总页面的80%以上
        # - 适用情况：可能没有一个页眉是完全相同的，但是存在子串一样
        # - 比如：情况1中的页眉和页码结合在一起，形如："xxx论文/期刊 第1页"、"xxx论文/期刊 第2页"...
        else:
            # 避免在页数很少的文档中因巧合而错误地识别出公共子串
            if len(pages) > 5:
                # # 避免出现第一行文本超长的情况，中文单行文本一般情况下最多不会超过50个字符
                # page_header_counter = {
                #     key: value for key, value in page_header_counter.items() 
                #     if len(key) <= 50
                # }
                max_substring_condition3 = find_common_substrings_optimized(
                    page_header_counter,
                    min_total_count=2, # 公共子串出现的最少频次
                    min_len=5          # 公共子串的最小长度
                )
                # todo 最好设置一个公共子串的种类数量，可以有效避免一些误判
                if sum(max_substring_condition3.values()) / len(pages) > freq_threshold:
                    for page in pages:
                        if page.lines:
                            if any([
                                substring for substring in max_substring_condition3.keys() 
                                if substring in page.lines[0].text.replace(' ', '')
                            ]):
                                deleted_header.append(page.lines[0].text)
                                page.lines.pop(0)
    # 页眉是纯页码的情况
    if not deleted_header:
        footer_pattern = r"^(?:\d+|[•—\.\-][0-9]+[•—\.\-]|[IVX]+|[\u2160-\u216F]+|第[0-9]+页|[\d]+[/][\d]+)$"
        page_header_list = [header for header in page_header_list if re.search(footer_pattern, header)]
        if len(page_header_list) / len(pages) > freq_threshold:
            for page in pages:
                if page.lines:
                    if any([
                        substring for substring in page_header_list 
                        if substring in page.lines[0].text.replace(' ', '')
                    ]):
                        deleted_header.append(page.lines[0].text)
                        page.lines.pop(0)

    logger.warning(f'去除页眉: {deleted_header}')

    # 页脚
    # 1. 纯数字页码，"1", "2"
    # 2. 纯罗马数字，"I", "II"
    # 3. 第X页型，"第1页"
    # 4. "•1•", "-1-", ".1."
    # 5. "1/6", "2/6"
    footer_pattern = re.compile(r"^(?:\d+|[·•—\.\-][0-9]+[·•—\.\-]|[IVX]+|[\u2160-\u216F]+|第[0-9]+页|[\d]+[/][\d]+|—\s*\d+\s*—)$")


    deleted_footer = []
    deleted_footer_text = set()
    candidate_footer = []
    for page_i, page in enumerate(pages):
        if len(page.lines) == 0:
            continue

        # 双行页脚
        lines_len = len(page.lines)
        for line_i in range(lines_len - 1, max(lines_len - 3, -1), -1):
            line = page.lines[line_i]
            if line.top > page.bbox[3] * 0.8:
                line_string = line.text.replace(' ', '')
                m_res = footer_pattern.search(line_string)
                if m_res:
                    deleted_footer.append([line.text, page_i, line_i])
                else:
                    # 仅对最后一行进行相似字符串页脚检测
                    if line_i == lines_len - 1:
                        candidate_footer.append([line.text, page_i, line_i])

    footer_score = [0] * len(candidate_footer)
    for i, c_footer_1 in enumerate(candidate_footer):
        for j, c_footer_2 in enumerate(candidate_footer[i+1:]):
            similar_score = difflib.SequenceMatcher(None, c_footer_1[0], c_footer_2[0]).ratio()
            if similar_score > 0.6:
                footer_score[i] += 1
                footer_score[i+1+j] += 1
    footer_score = [a/len(footer_score) for a in footer_score]
    for i in range(len(candidate_footer) - 1, -1, -1):
        if footer_score[i] > 0.6:
            deleted_footer.append(candidate_footer[i])

    deleted_footer = sorted(deleted_footer, key=lambda x: (x[1], x[2]), reverse=True)
    for footer_text, page_index, line_index in deleted_footer:
        pages[page_index].lines.pop(line_index)
        deleted_footer_text.add(footer_text)

    logger.warning(f'去除页脚: {pformat(deleted_footer_text)}')

    return pages


def remove_attachment_line(pages: List[Page]) -> List[Page]:
    # 移除附录(附件)A B C ... | 附件 1 2 3 ...
    # attachment_pattern = r"^(?:附\s*件\s*[:a-zA-Z\d]+|附\s*录\s*[:a-zA-Z\d]+)"
    attachment_pattern = r'^(附件[:：]{0,1}[a-zA-Z\d一二三四五六七八九十]*)$'

    deleted_text = []
    for page in pages:
        if len(page.lines) == 0:
            continue

        line = page.lines[0]
        line_string = line.text.strip()
        line_string = line_string.replace(' ', '')
        m_res = re.search(attachment_pattern, line_string)
        if m_res:
            deleted_text.append(line_string)
            page.lines.pop(0)

    logger.warning(f'去除附件: {deleted_text}')

    return pages


def remove_contents_page(pages: List[Page]):
    """
    去除目录页

    """
    contents_page_index = []
    for page_i, page in enumerate(pages):
        for line in page.lines[0:len(page.lines) // 2]:
            if line.text.replace(' ', '') in ['目录', '目次']:
                contents_page_index.append(page_i)
                break
            if line.type != "table" and line.text.count('...') >= 10 or line.text.count('…') >= 10 or line.text.count(
                    '···') >= 10:
                contents_page_index.append(page_i)
                break

    for index in sorted(contents_page_index, reverse=True):
        pages.pop(index)

    logger.warning(f'去除目录页: {[a+1 for a in contents_page_index]}')

    return pages


def remove_empty_page(pages: List[Page]):
    """
    """
    empty_page_indexs = []
    for page_i, page in enumerate(pages):
        if len(page.lines) == 0:
            empty_page_indexs.append(page_i)

    for page_i in sorted(empty_page_indexs, reverse=True):
        pages.pop(page_i)

    return pages


@calculate_time
def remove_useless_line(pages: List[Page]):
    """
    1、去除文号:    国函（\d）\d号、国家电网办【\d】〔\d〕\d号、法【\d】〔\d〕\d号
    2、去除公司名:  公司|大学|学院|集团|机构|办公室|研究院
    3、去除日期:    yyyy-mm-dd | yyyy年m月d日 | mm/dd/yyyy | Aug. 25th, yyyy | dd-mmm-yyyy | yyyy.m.d
    4、去除  前言、引言、结束语、摘要，编制说明
    """
    pattern_document_num = r"^[(\（]?(法|国函|国家电网办)\s?[(\（\〔]?\d+[)\）\〕]?\d+\s?号[)\）]?$"
    pattern_unit = r"^[\u4e00-\u9fa5]{2,10}(公司|大学|学院|集团|机构|办公室|研究院)$"
    pattern_date = r"^[(\（]?[0-9]{4}-[0-9]{2}-[0-9]{2}[)\）]?$|^[(\（]?[0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日[)\）]?$|[(\（]?^[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}[)\）]?$|^[(\（]?[a-zA-Z]{3}\. [0-9]{1,2}(st|nd|rd|th), [0-9]{4}[)\）]?$|^[(\（]?[0-9]{1,2}-[a-zA-Z]{3}-[0-9]{4}[)\）]?$|^[(\（]?[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}[)\）]?$"
    pattern_fixed_words = r"^前\s?言|引\s?言|结束语|摘\s?要|编制\s?说明$"

    pattern = re.compile(f'{pattern_document_num}|{pattern_unit}|{pattern_date}|{pattern_fixed_words}')
    pattern_blank = re.compile('\s+')
    del_useless_text = []

    for _, page_i in enumerate(pages):
        del_useless_line_index = []
        for line_i, line in enumerate(page_i.lines):
            if pattern.search(pattern_blank.sub("", line.text)):
                del_useless_line_index.append(line_i)
                del_useless_text.append(line.text)

        for line_i in sorted(del_useless_line_index, reverse=True):
            page_i.lines.pop(line_i)

    logger.warning(f'去除单行的无用文本{pformat(del_useless_text)}')

    return pages
