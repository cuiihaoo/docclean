from distutils.core import setup
from Cython.Build import cythonize
# 添加需要编译的python文件，最好是绝对路径
setup(ext_modules=cythonize([
    "./app/doc_cleaner/*.py",
    "./app/doc_cleaner/formula/*.py",
    # "./app/doc_cleaner/parser/*.py",
    # "./app/doc_cleaner/scripts/*.py",
]))
