import bisect

from .element import Line



def check_table_text(page_table_boundary, text_line):
    """检查每一个line中的text是否是table_text"""
    flag = False
    for boundary in page_table_boundary:
        # （目前不考虑分栏的情况）表格中的文字符合text_line在boundary中，即文字的top>边框的top、文字的bottom<边框的bottom
        # if boundary['top'] < text_line.top and boundary['bottom'] > text_line.bottom:
        #     flag = True
        if boundary[1] < (text_line.bottom+text_line.top)/2 and boundary[3] > text_line.top:
            flag = True
            break

    return flag


def insert_table_text(table_texts, table_boundaries, lines):
    """获取每一个page的所有表格，组装为markdown格式，然后找到插入的位置并插入。"""
    # 插入表格Line
    assert len(table_texts) == len(table_boundaries)
    for text, boundary in zip(table_texts, table_boundaries):
        temp_list = [table_char for table_line in text for table_char in table_line]
        if not all(x == "" or x is None for x in temp_list):
            markdown_table = "| " + " | ".join([cell.replace("\n", "") if cell else "" for cell in text[0]]) + " |\n"
            markdown_table += "| " + " | ".join(["---"] * len(text[0])) + " |\n"
            for row in text[1:]:
                markdown_table += "| " + " | ".join([cell.replace("\n", "") if cell else "" for cell in row]) + " |\n"
            line = Line(markdown_table, *boundary, type='table')

            bottoms = [a.bottom for a in lines]
            index = bisect.bisect_left(bottoms, line.bottom)
            lines.insert(index, line)

    return lines


# @calculate_time
def restore_table(table_text, table_boundaries, lines):
    """
    恢复一页中的表格，并将其插入合适的位置，删去lines中的被当做text的表格内容
    """
    lines = [line for line in lines if not check_table_text(table_boundaries, line)]
    lines = insert_table_text(table_text, table_boundaries, lines)

    return lines
