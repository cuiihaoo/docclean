import bisect

from .element import Line


def restore_image(bbox, lines, image_location=False, image_filename=None):
    """
    恢复图片到文档中，在合适的位置插入图片行

    Args:
        bbox: 图片边界框 [x0, y0, x1, y1]
        lines: 文档行列表
        image_location: 是否包含图片位置信息
        image_filename: 图片文件名

    Returns:
        包含图片行的文档行列表
    """
    # TODO 去除图片所占据的文字或表格

    line_bottoms = [a.bottom for a in lines]
    # 插入image Line
    index = bisect.bisect_left(line_bottoms, bbox[3])
    if image_location:
        image_line = Line(f'<img src="image/{image_filename}">', *bbox, type='image')
    else:
        image_line = Line('', *bbox, type='image')
    lines.insert(index, image_line)

    return lines
