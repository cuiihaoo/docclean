from distutils.core import setup
from Cython.Build import cythonize
from pathlib import Path
import shutil
import sys

# 删除__pycache__
def remove_pycache(directory):
    directory_path = Path(directory)
    for pycache_path in directory_path.rglob("__pycache__"):
        if pycache_path.is_dir():
            print(f"Deleting: {pycache_path}")
            shutil.rmtree(pycache_path)


if __name__ == "__main__":
    # 将项目根目录加入 Python 路径
    sys.path.append("/workspace/")

    # 工作目录
    work_path = "/workspace/app/olmocr"

    # 指定编译范围
    py_files = [
        str(p) for p in Path(work_path).rglob("*.py") 
        if not (p.name == "__init__.py" or p.name.startswith("test_") or p.name == "pipeline.py")
    ]

    # 编译
    setup(
        ext_modules=cythonize(
            py_files,
            compiler_directives={
                "language_level": "3",  # Python 3 兼容
                "embedsignature": False  # 不保留函数签名（增强保护）
            }
        )
    )

    # 构建完成后删除.c和.py文件
    for py_file in py_files:
        py_path = Path(py_file)
        # 删除.c文件
        c_file = py_path.with_suffix(".c")
        if c_file.exists():
            c_file.unlink()
        # 删除.py文件
        if py_path.exists():
            py_path.unlink()

    # 删除__pycache__
    remove_pycache(work_path)