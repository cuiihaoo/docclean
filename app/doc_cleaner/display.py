import pymupdf


def draw_box(page: pymupdf.Page, x0, top, x1, bottom, box_type):
    """
    在PDF页面上绘制矩形框和标注文字，用于调试显示。
    
    :param page: PyMuPDF页面对象
    :param x0: 左边界坐标
    :param top: 上边界坐标  
    :param x1: 右边界坐标
    :param bottom: 下边界坐标
    :param box_type: 框的类型标注文字
    """
    shape = page.new_shape()
    rect = pymupdf.Rect(x0, top, x1, bottom)
    shape.draw_rect(rect)
    shape.finish(color=[1, 0, 0])
    shape.commit()
    page.insert_text((x0, top), box_type, color=[1, 0, 0])
