import time

from app.core.logger import logger

from PIL import Image
import numpy as np

def calculate_time(func):
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        logger.info(f'函数 {func.__name__} 执行时间为：{execution_time:.5f} 秒')
        return result
    return wrapper





def check_image_valid(image_bbox, page_bbox):
    """
    检查页面中的图片是否合理，水印图片覆盖整个页面，其右侧坐标会影响段落还原
    """
    # 坐标小于0无效
    if any(a < 0 for a in image_bbox):
        return False

    # 坐标超出页面边界无效
    if image_bbox[2] > page_bbox[2] or image_bbox[3] > page_bbox[3]:
        return False

    # 图片坐标占比超出页面90%无效
    if (image_bbox[2] - image_bbox[0]) / page_bbox[2] > 0.9 or (image_bbox[3] - image_bbox[1]) / page_bbox[3] > 0.9:
        return False

    return True



# 是否图片背景为纯色
def is_pure_color(img):


    img = img.convert("RGBA")  # 确保图片有透明度通道，以便正确处理透明像素

    # 获取第一个非透明像素的颜色（如果有的话）
    first_pixel = None
    for x in range(img.width):
        for y in range(img.height):
            if img.getpixel((x, y))[3] != 0:  # 检查alpha值（透明度），非0表示非透明
                first_pixel = img.getpixel((x, y))[:3]  # 获取RGB值，忽略alpha通道
                break
        if first_pixel is not None:
            break
    if first_pixel is None:  # 如果没有找到非透明像素，则认为图片全透明或全黑等，视具体需求而定
        return True  # 这里可以根据实际需求调整返回值，例如全黑也可以认为是纯色的一种特殊情况

    # 遍历图片的每一个非透明像素
    for x in range(img.width):
        for y in range(img.height):
            pixel = img.getpixel((x, y))[:3]  # 获取RGB值，忽略alpha通道
            if pixel != first_pixel:  # 全黑也算作纯色的一种特殊情况
                return False

    # 如果所有像素都相同，则返回True
    return True



def dhash(image, size=8):
    """
    计算图片的 dHash 值
    :param image: PIL.Image 对象
    :param size: 哈希大小（默认为 8）
    :return: dHash 字符串
    """
    # 调整图片大小
    image = image.resize((size + 1, size))
    # 转换为灰度图
    image = image.convert('L')
    # 获取像素值
    pixels = np.array(image)
    # 计算差异
    diff = pixels[:, 1:] > pixels[:, :-1]
    # 转换为哈希字符串
    return ''.join(map(lambda x: '1' if x else '0', diff.flatten()))

def hamming_distance(hash1, hash2):
    """
    计算两个哈希值的汉明距离
    :param hash1: 第一个哈希值
    :param hash2: 第二个哈希值
    :return: 汉明距离
    """
    return sum(c1 != c2 for c1, c2 in zip(hash1, hash2))

def cut_image(image, width,height):
    """
    将图片切割为指定数量
    :param image: 图片路径
    :param width: 宽
    :param heigth: 高
    :块的数量（默认为 4）
    :return: 图片块列表
    """
    # image = Image.open(image_path)
    # width, height = image.size
    # 计算每块的大小
    block_width = width // 2
    block_height = height // 2
    # 切割图片
    blocks = []
    for i in range(2):
        for j in range(2):
            left = j * block_width
            upper = i * block_height
            right = left + block_width
            lower = upper + block_height
            block = image.crop((left, upper, right, lower))
            blocks.append(block)
    return blocks

def compare_blocks(blocks):
    """
    比较图片块的相似性
    :param blocks: 图片块列表
    """
    hashes = [dhash(block) for block in blocks]
    results = []
    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            distance = hamming_distance(hashes[i], hashes[j])
            similarity = 1 - (distance / len(hashes[i]))
            results.append(similarity)
    if np.mean(results) > 0.62:
        return True
    else:
        return False






