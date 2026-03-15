from typing import List
from enum import Enum
import re

import numpy as np
from sklearn.cluster import DBSCAN

from .element import Line, Page
from .utils import calculate_time, check_image_valid
from app.core.logger import logger



def check_line_rightmost(page: Page):
    """
    判断行是否到最右端，通过DBSCAN聚类算法判断最右行是否能够聚成一类，如果可以则用DBSCAN结果作为是否到最右端，如果不行则延用阈值判断
    """
    line_right_list = [
        [a_i, a.x1] for a_i, a in enumerate(page.lines)
        if a.type == 'text' or (a.type == 'image' and check_image_valid([a.x0, a.top, a.x1, a.bottom], page.bbox))
    ]
    # 无法获取可参与判断最右端的行，则判定为全都未达到最右端
    if len(line_right_list) == 0:
        return [False] * len(page.lines)

    line_rights = np.array(line_right_list)
    max_right_index = np.argmax(line_rights[:, 1])
    X = line_rights[:, 1].reshape((-1, 1))
    clustering = DBSCAN(eps=10, min_samples=2).fit(X)
    labels = clustering.labels_
    max_right_label = labels[max_right_index]
    # max_right_label = -1
    if max_right_label == -1:
        # 未能通过聚类找到页面右边，则直接取最大值
        page_line_right = line_rights[max_right_index, 1]
        rightmost_flags = []
        for line in page.lines:
            flag = is_line_at_right_edge(line, page_line_right)
            rightmost_flags.append(flag)
    else:
        rightmost_flags = [False] * len(page.lines)
        for label_i, label in enumerate(labels):
            if label == max_right_label:
                line_index = int(line_rights[label_i, 0])
                rightmost_flags[line_index] = True

    return rightmost_flags


def is_line_at_right_edge(line: Line, max_right, threshold=20) -> bool:
    """
    Check if line is at right edge.
    使用比例判断（>=90%）或绝对距离判断（<threshold）
    """
    ratio_flag = line.x1 / max_right >= 0.9
    distance_flag = abs(line.x1 - max_right) < threshold

    return ratio_flag or distance_flag


class RelIndent(Enum):
    LEFT = 0
    SAME = 1
    RIGHT = 2
    MUCH_LEFT = 3


def compare_indent(cur_line: Line, prev_line: Line, threshold1=20, threshold2=100) -> RelIndent:
    if cur_line.x0 < prev_line.x0 - threshold1:
        if cur_line.x0 < prev_line.x0 - threshold2:
            return RelIndent.MUCH_LEFT
        else:
            return RelIndent.LEFT
    elif cur_line.x0 > prev_line.x0 + threshold1:
        return RelIndent.RIGHT
    else:
        return RelIndent.SAME


class ParagraphRestorer:
    def __init__(self):
        self.prev_line = None
        self.prev_rightmost_flag = 0
        self.prev_page_bottom = 0
        self.prev_special_indent_flag = False
        self.prev_para_flag = False
        self.special_indent_pattern = r'^[a-z][\)）][ ]*|^\d{1,2}[\)）][ ]*|^[——]'

    def update_prev_status(self, line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag) -> None:
        """
        更新上一行段落状态
        """
        self.prev_line = line
        self.prev_special_indent_flag = special_indent_flag
        self.prev_para_flag = new_para_flag
        self.prev_rightmost_flag = rightmost_flag
        self.prev_page_bottom = page_bottom

    def run(self, line: Line, line_index, rightmost_flag, page_bottom):
        new_para_flag = False
        special_indent_flag = False

        # 处理a) 1)这种缩进
        if line.type == 'text':
            m_res = re.search(self.special_indent_pattern, line.text)
            if m_res:
                logger.debug(f'============ 找到特殊缩进标识 ============')
                special_indent_flag = True
            else:
                special_indent_flag = False

        # 全局第一行
        if not self.prev_line:
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag

        # 若本行不为text型，则本行为新段
        if line.type != 'text':
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag
        # 若本行与前行类型不一致，则本行为新段
        elif line.type != self.prev_line.type:
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag

        # 前行所在页为未到尾页，则本页第一行立即为新段
        if line_index == 0 and self.prev_line.top < self.prev_page_bottom * 0.5:
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag

        # 本行被识别为title，则为新段
        if line.is_title:
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag

        # 若本行有特殊缩进，则本行为新段
        if special_indent_flag:
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag

        if not self.prev_rightmost_flag:
            new_para_flag = True
            self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
            return new_para_flag
        # 前行在最右，比较缩进
        else:
            # 比较当前行和前一行的缩进
            rel_indent = compare_indent(line, self.prev_line)
            # 本行起始比前行更右，本行一般为新段，但需要看是否有特殊缩进
            if rel_indent == RelIndent.RIGHT:
                # 前行有a) 1)特殊缩进，则本行和前行同段
                if self.prev_special_indent_flag:
                    new_para_flag = False
                    self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
                    return new_para_flag
                else:
                    new_para_flag = True
                    self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
                    return new_para_flag
            # 本行起始比前行更左，则本行为旧段
            elif rel_indent == RelIndent.LEFT:
                new_para_flag = False
                self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
                return new_para_flag
            # 本行起始比前行左得太多了，说明段落缩进变化了，则本行为新段
            elif rel_indent == RelIndent.MUCH_LEFT:
                new_para_flag = True
                self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
                return new_para_flag
            # 本行起始和前行起始基本平齐
            else:
                new_para_flag = False
                self.update_prev_status(line, rightmost_flag, page_bottom, special_indent_flag, new_para_flag)
                return new_para_flag


@calculate_time
def restore_paragraph2(pages: List[Page]):
    """
    Restore paragraph from pages.
    依靠前后行的对比和行所在页面信息，共同确定本行是否为新段
    修改page.lines[].is_new_paragraph
    """
    page_bottom = 0
    paragraph_restorer = ParagraphRestorer()

    for page_i, page in enumerate(pages):
        rightmost_flags = check_line_rightmost(page)
        if page_i != 0:
            page_bottom = page.bbox[3]
        for line_i, line in enumerate(page.lines):
            line.is_new_paragraph = paragraph_restorer.run(line, line_i, rightmost_flags[line_i], page_bottom)
