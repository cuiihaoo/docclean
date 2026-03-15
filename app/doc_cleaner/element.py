import re
from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class Line:
    text: str
    x0: int
    top: int
    x1: int
    bottom: int
    # text or table or image or formula
    type: str = 'text'
    is_title: bool = False
    title_level: int = 0
    is_new_paragraph: bool = False


class Page:
    def __init__(self, lines: List[Line], bbox: Tuple[int, int, int, int], orig_num: int = -1) -> None:
        # bbox: (x0, y0, x1, y1)
        self.bbox = bbox
        self.lines = lines
        self.orig_num = orig_num


class Part:
    def __init__(self, title='', title_level=-1,paras=None, page_num=None, text_bbox=None,related_images:List[str]=None,details:dict=None):
        """
        :param title: 章节标题
        :param title_level: 章节级别
        :param paras: 段落内容
        :param page_num: 该章节占据的页码范围
        :param text_bbox: 该章节占据的页面内的坐标
        :param related_images: 该章节包含的图片
        :param details: 该章节包含的详细信息
        """
        self.title = title
        self.title_level = title_level
        if paras is None:
            paras = []
        self.paras: List[str] = paras
        if page_num is None:
            page_num = []
        self.page_num = page_num
        if text_bbox is None:
            text_bbox = []
        self.text_bbox = text_bbox
        if related_images is None:
            related_images = []
        self.related_images = related_images
        if details is None:
            details = {}
        self.details = details

    def is_empty(self):
        return len(self.title) == 0 and len(self.paras) == 0


def pages_to_parts(pages: List[Page]) -> List[Part]:
    def merge_table(part: Part):
        ## 跨页表格的表头合并
        if len(part.paras) > 0:
            for i, para in enumerate(reversed(part.paras)):
                length = len(part.paras)
                if i == length-1:
                    break
                count_cur = para.splitlines()[0].count("|") if para.splitlines() else 0
                count_pre = part.paras[length-i-2].splitlines()[-1].count("|") if part.paras[length-i-2].splitlines() else 0
                if 2 < count_cur == count_pre:
                    ## 如果均为表格，且表宽度一致，认定为需要衔接，需判断衔接方式
                    para_list = para.splitlines()
                    ## case1: 以｜---｜衔接
                    #print(para_list)
                    if  "|---|" in para_list[0]:
                        para = "\n".join(para_list[1:])
                    ## case2: 以｜column｜\n｜---｜衔接
                    elif "|---|" in para_list[1]:
                        del para_list[1]
                        para = "\n".join(para_list)
                    else:
                        continue
                    part.paras[length-i-2] += "\n"
                    part.paras[length-i-2] += para
                    part.paras[length-i-1]=""

        return part

    parts: List[Part] = []
    part = Part()
    for page in pages:
        for line in page.lines:
            # 是否为标题
            if line.is_title:
                if part.is_empty():
                    part.title = line.text
                    part.title_level = line.title_level
                else:
                    part = merge_table(part)
                    parts.append(part)
                    part = Part(title=line.text, title_level=line.title_level)
            else:
                # 是否为新段
                if line.is_new_paragraph:
                    if re.search(r'<img\s+[^>]*?>',line.text):
                        filenames = re.findall(r'<img\s+[^>]*?src="([^"]+)"', line.text)
                        filename = filenames[0].split('/')[-1]
                        if filename not in part.related_images:
                            part.related_images.append(filename)
                        # 同时将包含图片标签的内容添加到段落中
                        part.paras.append(line.text)
                    else:
                        part.paras.append(line.text)
                else:
                    # 没有可以接续的段，应该和标题同段
                    if len(part.paras) == 0:
                        # 检查追加后的标题长度是否超过限制
                        from ..config import settings
                        potential_title = part.title + line.text
                        if len(potential_title) <= settings.title_length_threshold:
                            part.title += line.text
                        else:
                            # 如果追加后超过长度限制，作为新段落处理
                            part.paras.append(line.text)
                    else:
                        # 第一个段落
                        if len(part.paras) == 0:
                            part.paras.append(line.text)
                        else:
                            part.paras[-1] += line.text
            # 合并page_num和text_bbox逻辑
            if len(part.page_num) == 0:
                part.page_num.append(page.orig_num)
                part.text_bbox.append([line.x0, line.top, line.x1, line.bottom])
            else:
                if part.page_num[-1] == page.orig_num:
                    if line.x0 < part.text_bbox[-1][0]:
                        part.text_bbox[-1][0] = line.x0
                    if line.x1 > part.text_bbox[-1][2]:
                        part.text_bbox[-1][2] = line.x1
                    part.text_bbox[-1][3] = line.bottom
                else:
                    part.page_num.append(page.orig_num)
                    part.text_bbox.append([line.x0, line.top, line.x1, line.bottom])

            # 同时构建details：将当前行的内容添加到对应页面的details中
            if page.orig_num not in part.details:
                part.details[page.orig_num] = line.text
            else:
                part.details[page.orig_num] += "\n" + line.text


    if not part.is_empty():
        part = merge_table(part)
        parts.append(part)

    return parts
