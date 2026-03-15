import hashlib


def generate_md5(input_string):
    # 创建一个md5对象
    md5_hash = hashlib.md5()
    # 更新哈希对象使用输入字符串
    md5_hash.update(input_string.encode("utf-8"))
    # 获取16进制哈希值
    hex_dig = md5_hash.hexdigest()
    return hex_dig