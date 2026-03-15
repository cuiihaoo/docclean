import base64
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import List, Optional



from app.config import settings
from app.exceptions import UnsupportedFormatError

# from .parser import classify_pdf
from .high_quality import FULL_PROCESS_LIST, BASIC_PROCESS_LIST
from app.core.logger import logger
from .md_cleaner import MDCleaner
from .pdf_cleaner import PDFCleaner
from .txt_cleaner import TXTCleaner
from .ocr_cleaner import OcrCleaner
from .base_cleaner import BaseCleaner


def create_doc_cleaner(
    filepath: str,
    work_mode: str = settings.work_mode,
    enable_cleaning: bool = False,
    libreoffice_bin=None,
    image_location=True,
    remove_formula=False,
    high_quality=True,
    high_quality_process_list: Optional[List] = None,
    debug_display=False,
) -> BaseCleaner:
    """
    文档清理器工厂函数

    Args:
        filepath: 文件路径
        work_mode: 工作模式 ("rule", "ocr", "auto")
        enable_cleaning: 是否启用清洗
        libreoffice_bin: LibreOffice二进制路径
        image_location: 是否保留图片位置信息
        remove_formula: 是否移除公式
        high_quality: 是否启用高质量处理
        high_quality_process_list: 高质量处理列表
        debug_display: 是否启用调试显示

    Returns:
        BaseCleaner: 具体的清理器实例
    """
    logger.info(f"create_doc_cleaner调用，work_mode: {work_mode}, enable_cleaning: {enable_cleaning}")

    # 文件存在性检查
    if not Path(filepath).exists():
        raise FileNotFoundError(f'文件不存在: {filepath}')

    # 获取文件类型
    doc_type = Path(filepath).suffix.lower()

    # 根据 enable_cleaning 参数选择处理列表
    if high_quality_process_list is None:
        if enable_cleaning:
            high_quality_process_list = FULL_PROCESS_LIST
            logger.info("使用完整清洗配置 (FULL_PROCESS_LIST)")
        else:
            high_quality_process_list = BASIC_PROCESS_LIST
            logger.info("使用基础解析配置 (BASIC_PROCESS_LIST)")

    # 如果没有传入 libreoffice_bin，使用配置中的值
    if libreoffice_bin is None:
        libreoffice_bin = settings.libreoffice_bin

    # 根据工作模式分发处理逻辑
    if work_mode == "rule":
        return _create_rule_cleaner(
            filepath, doc_type, enable_cleaning, libreoffice_bin,
            image_location, remove_formula, high_quality,
            high_quality_process_list, debug_display
        )
    elif work_mode == "ocr":
        return _create_ocr_cleaner(
            filepath, doc_type, enable_cleaning, libreoffice_bin,
            image_location, remove_formula, high_quality,
            high_quality_process_list, debug_display
        )
    elif work_mode == "auto":
        return _create_auto_cleaner(
            filepath, doc_type, enable_cleaning, libreoffice_bin,
            image_location, remove_formula, high_quality,
            high_quality_process_list, debug_display
        )
    else:
        raise ValueError(f"不支持的工作模式: {work_mode}")


def _create_rule_cleaner(
    filepath: str, doc_type: str, enable_cleaning: bool, libreoffice_bin,
    image_location: bool, remove_formula: bool, high_quality: bool,
    high_quality_process_list: List, debug_display: bool
) -> BaseCleaner:
    """Rule模式的清理器创建逻辑"""
    logger.info(f"Rule模式处理文件: {filepath}, 文件类型: {doc_type}")

    # Rule模式不支持图像格式
    if doc_type in [".jpg", ".jpeg", ".png"]:
        raise UnsupportedFormatError(doc_type, "rule")

    if doc_type == ".pdf":
        # 创建PDFCleaner来检测是否为扫描件
        cleaner = PDFCleaner(
            filepath,
            image_location=image_location,
            remove_formula=remove_formula,
            high_quality=high_quality,
            debug_display=debug_display,
            high_quality_process_list=high_quality_process_list,
        )

        # Rule模式下，如果是扫描件则抛出异常
        if cleaner.is_scanned_pdf():
            raise UnsupportedFormatError(".pdf", "rule", "扫描件PDF")

        return cleaner

    elif doc_type == ".ofd":
        return _handle_ofd_file(
            filepath, image_location, remove_formula, high_quality,
            debug_display, high_quality_process_list
        )

    elif doc_type in [".doc", ".docx", ".wps", ".xlsx", ".ppt", ".pptx", ".xls"]:
        return _handle_office_file(
            filepath, libreoffice_bin, image_location, remove_formula,
            high_quality, debug_display, high_quality_process_list, "rule"
        )

    elif doc_type == ".txt":
        return TXTCleaner(filepath, high_quality_process_list=high_quality_process_list)

    elif doc_type == ".md":
        return MDCleaner(filepath, high_quality_process_list=high_quality_process_list)

    else:
        raise UnsupportedFormatError(Path(filepath).suffix, "rule")


def _create_ocr_cleaner(
    filepath: str, doc_type: str, enable_cleaning: bool, libreoffice_bin,
    image_location: bool, remove_formula: bool, high_quality: bool,
    high_quality_process_list: List, debug_display: bool
) -> BaseCleaner:
    """OCR模式的清理器创建逻辑"""
    logger.info(f"OCR模式处理文件: {filepath}, 文件类型: {doc_type}")

    # OCR模式支持所有格式，统一使用OcrCleaner
    if doc_type in [".jpg", ".jpeg", ".png", ".pdf"]:
        return OcrCleaner(filepath)

    elif doc_type == ".ofd":
        # OFD转PDF后使用OCR
        pdf_filepath = _convert_ofd_to_pdf(filepath)
        return OcrCleaner(pdf_filepath)

    elif doc_type in [".doc", ".docx", ".wps", ".xlsx", ".ppt", ".pptx", ".xls"]:
        # Office文档转PDF后使用OCR
        pdf_filepath = _convert_office_to_pdf(filepath, libreoffice_bin)
        return OcrCleaner(pdf_filepath)

    elif doc_type in [".txt", ".md"]:
        # 文本文档也可以使用OCR模式（虽然不常见）
        return OcrCleaner(filepath)

    else:
        raise UnsupportedFormatError(Path(filepath).suffix, "ocr")


def _create_auto_cleaner(
    filepath: str, doc_type: str, enable_cleaning: bool, libreoffice_bin,
    image_location: bool, remove_formula: bool, high_quality: bool,
    high_quality_process_list: List, debug_display: bool
) -> BaseCleaner:
    """Auto模式的清理器创建逻辑"""
    logger.info(f"Auto模式处理文件: {filepath}, 文件类型: {doc_type}")

    # 图像格式直接使用OCR
    if doc_type in [".jpg", ".jpeg", ".png"]:
        logger.info("图像格式，自动选择OCR模式")
        return OcrCleaner(filepath)

    # PDF文件需要检测是否为扫描件
    if doc_type == ".pdf":
        temp_cleaner = PDFCleaner(
            filepath,
            image_location=image_location,
            remove_formula=remove_formula,
            high_quality=high_quality,
            debug_display=debug_display,
            high_quality_process_list=high_quality_process_list,
        )

        if temp_cleaner.is_scanned_pdf():
            logger.info("检测到扫描件，自动选择OCR模式")
            return OcrCleaner(filepath)
        else:
            logger.info("检测到非扫描件，使用Rule模式")
            return temp_cleaner

    # 其他格式优先使用Rule模式
    try:
        return _create_rule_cleaner(
            filepath, doc_type, enable_cleaning, libreoffice_bin,
            image_location, remove_formula, high_quality,
            high_quality_process_list, debug_display
        )
    except UnsupportedFormatError:
        # 如果Rule模式不支持，则回退到OCR模式
        logger.info("Rule模式不支持，回退到OCR模式")
        try:
            return _create_ocr_cleaner(
                filepath, doc_type, enable_cleaning, libreoffice_bin,
                image_location, remove_formula, high_quality,
                high_quality_process_list, debug_display
            )
        except UnsupportedFormatError:
            # 如果OCR模式也不支持，抛出auto模式的异常
            logger.info("OCR模式也不支持，auto模式无法处理此文件格式")
            raise UnsupportedFormatError(doc_type, "auto")


def _handle_ofd_file(
    filepath: str, image_location: bool, remove_formula: bool, high_quality: bool,
    debug_display: bool, high_quality_process_list: List
) -> BaseCleaner:
    """处理OFD文件，转换为PDF后使用PDFCleaner"""
    from easyofd.ofd import OFD

    with open(filepath, "rb") as f:
        ofdb64 = str(base64.b64encode(f.read()), "utf-8")

    ofd = OFD()
    file_prefix = Path(filepath).stem

    # 使用统一临时路径服务创建转换目录
    try:
        from app.services.temp_path_service import get_temp_path_service
        temp_service = get_temp_path_service()
        out_dir = temp_service.get_conversion_path()
    except Exception as e:
        # 统一临时路径服务未初始化，系统无法正常运行
        logger.error(f"统一临时路径服务未初始化，OFD文件处理无法创建转换目录: {e}")
        logger.error("请确保在应用启动时调用 init_temp_path_service() 初始化服务")
        logger.error("系统退出以避免在Docker容器内创建不可控的临时文件")
        import sys
        sys.exit(1)

    ofd.read(ofdb64, save_xml=True, xml_name=out_dir / f"{file_prefix}_xml")
    pdf_bytes = ofd.to_pdf()
    pdf_filepath = out_dir / f"{file_prefix}.pdf"
    with open(pdf_filepath, "wb") as f:
        f.write(pdf_bytes)

    return PDFCleaner(
        str(pdf_filepath),
        image_location=image_location,
        remove_formula=remove_formula,
        high_quality=high_quality,
        debug_display=debug_display,
        high_quality_process_list=high_quality_process_list,
    )


def _convert_ofd_to_pdf(filepath: str) -> str:
    """将OFD文件转换为PDF，返回PDF文件路径"""
    from easyofd.ofd import OFD

    with open(filepath, "rb") as f:
        ofdb64 = str(base64.b64encode(f.read()), "utf-8")

    ofd = OFD()
    file_prefix = Path(filepath).stem

    # 使用统一临时路径服务创建转换目录
    try:
        from app.services.temp_path_service import get_temp_path_service
        temp_service = get_temp_path_service()
        out_dir = temp_service.get_conversion_path()
    except Exception as e:
        # 统一临时路径服务未初始化，系统无法正常运行
        logger.error(f"统一临时路径服务未初始化，OFD转换无法创建转换目录: {e}")
        logger.error("请确保在应用启动时调用 init_temp_path_service() 初始化服务")
        logger.error("系统退出以避免在Docker容器内创建不可控的临时文件")
        import sys
        sys.exit(1)

    ofd.read(ofdb64, save_xml=True, xml_name=out_dir / f"{file_prefix}_xml")
    pdf_bytes = ofd.to_pdf()
    pdf_filepath = out_dir / f"{file_prefix}.pdf"
    with open(pdf_filepath, "wb") as f:
        f.write(pdf_bytes)

    return str(pdf_filepath)


def _convert_office_to_pdf(filepath: str, libreoffice_bin) -> str:
    """将Office文档转换为PDF，返回PDF文件路径"""
    if not libreoffice_bin:
        raise Exception("未配置LibreOffice路径，请设置LIBREOFFICE_BIN环境变量")

    filepath_obj = Path(filepath)

    # 使用统一临时路径服务创建转换目录和系统目录
    try:
        from app.services.temp_path_service import get_temp_path_service
        temp_service = get_temp_path_service()
        outdir = temp_service.get_conversion_path()
        soffice_file = str(temp_service.get_system_path("soffice"))
    except Exception as e:
        # 统一临时路径服务未初始化，系统无法正常运行
        logger.error(f"统一临时路径服务未初始化，LibreOffice转换无法创建转换目录: {e}")
        logger.error("请确保在应用启动时调用 init_temp_path_service() 初始化服务")
        logger.error("系统退出以避免在Docker容器内创建不可控的临时文件")
        import sys
        sys.exit(1)
    cmd = f'{libreoffice_bin} --headless --convert-to \'pdf:draw_pdf_Export:{{"UseLosslessCompression":{{"type":"boolean","value":"True"}}}}\' \'-env:UserInstallation=file://{soffice_file}\' --outdir "{outdir}" "{filepath}"'
    times = 2
    pdf_filepath = outdir / f"{filepath_obj.stem}.pdf"
    while times > 0:
        process = subprocess.Popen(
            cmd,
            shell=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
        )
        resp = ""
        while True:
            line = process.stdout.readline()
            if not line and process.poll() is not None:
                break
            if line:
                resp += line + "\n"
            time.sleep(0.1)

        process.wait(timeout=120)
        if pdf_filepath.is_file():
            break
        else:
            times -= 1
            if not pdf_filepath.is_file() and times == 0:
                raise Exception(f"文件错误: word转pdf失败, 执行命令: {cmd}, 转换返回：{resp}")
    time.sleep(0.1)
    shutil.rmtree(soffice_file)

    logger.info(f"Converted to {pdf_filepath}")
    return str(pdf_filepath)


def _handle_office_file(
    filepath: str, libreoffice_bin, image_location: bool, remove_formula: bool,
    high_quality: bool, debug_display: bool, high_quality_process_list: List, work_mode: str
) -> BaseCleaner:
    """处理Office文件，转换为PDF后根据工作模式选择处理器"""
    pdf_filepath = _convert_office_to_pdf(filepath, libreoffice_bin)

    if work_mode == "ocr":
        return OcrCleaner(pdf_filepath)
    else:
        # rule 或 auto 模式
        temp_cleaner = PDFCleaner(
            pdf_filepath,
            image_location=image_location,
            remove_formula=remove_formula,
            debug_display=debug_display,
            high_quality=high_quality,
            high_quality_process_list=high_quality_process_list,
        )

        # 如果是 auto 模式且为扫描件，则使用 OCR
        if work_mode == "auto" and temp_cleaner.is_scanned_pdf():
            logger.info("检测到扫描件，自动选择OcrCleaner进行OCR清洗")
            return OcrCleaner(pdf_filepath)
        else:
            logger.info(f"使用PDFCleaner，work_mode: {work_mode}")
            return temp_cleaner



