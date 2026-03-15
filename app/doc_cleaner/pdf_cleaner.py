import json
import re
import shutil
import tempfile
import traceback
from PIL import Image

from dataclasses import asdict
from pathlib import Path
from pprint import pformat
from typing import Dict, List, Optional

import pdfplumber
import pdfplumber.page
import pymupdf

from .convert_remove import (
    convert_whitespace,
    remove_attachment_line,
    remove_contents_page,
    remove_empty_line,
    remove_empty_page,
    remove_formula_line,
    remove_garbage_char,
    remove_header_footer_line,
    remove_useless_line,
)
from .display import draw_box
from .element import Line, Page, Part, pages_to_parts
from .high_quality import high_quality_process, remove_empty_para, remove_empty_part
from app.core.logger import logger
from .restore_image import restore_image
from .restore_paragraph import restore_paragraph2
from .restore_part import restore_part_regex_stack
from .restore_table import restore_table
from .section import Section
from .snowflake import IdWorker
from .utils import calculate_time, check_image_valid
from .base_cleaner import BaseCleaner



class PDFCleaner(BaseCleaner):
    def __init__(
        self,
        filepath,
        image_location=False,
        remove_formula=False,
        high_quality=True,
        debug_display=False,
        high_quality_process_list: Optional[List] = None,
    ) -> None:
        super().__init__(filepath)
        self.image_location = image_location
        self.remove_formula = remove_formula
        self.pdf = None
        self.pdf_mu = None
        self.inner_outlines: List[List[int, str]] = []
        self.pages: List[Page] = []
        self.parts: List[Part] = []
        self.paras: List = []
        self.sections: List[Section] = []
        self.images_box: Dict[str, List] = {}
        # 使用统一临时路径服务创建图片目录
        try:
            from app.services.temp_path_service import get_temp_path_service
            temp_service = get_temp_path_service()
            self.temp_image_dir = str(temp_service.get_images_path())
        except Exception as e:
            # 统一临时路径服务未初始化，系统无法正常运行
            logger.error(f"统一临时路径服务未初始化，PDFCleaner无法创建图片目录: {e}")
            logger.error("请确保在应用启动时调用 init_temp_path_service() 初始化服务")
            logger.error("系统退出以避免在Docker容器内创建不可控的临时文件")
            import sys
            sys.exit(1)
        self.img_lcnt = 0
        self.img_wcnt = 0
        self.img_ocnt = 0
        self.high_quality = high_quality
        if high_quality_process_list is None:
            high_quality_process_list = []
        self.high_quality_process_list = high_quality_process_list
        self.debug_display = debug_display
        if debug_display:
            self.debug_display_filepath = tempfile.mktemp(suffix=".pdf")

    def open_document(self):
        if self.filepath.suffix.lower() != ".pdf":
            raise Exception(f"文件错误: 文档格式不支持{self.filepath}")
        self.pdf = pdfplumber.open(str(self.filepath))
        self.pdf_mu = pymupdf.open(str(self.filepath))

    def close_document(self):
        if self.pdf:
            self.pdf.close()
        if self.pdf_mu:
            self.pdf_mu.close()

    @calculate_time
    def extract_pages_mu(self):
        """
        Extract pages from PyMupDF
        """
        for pdf_page in self.pdf_mu:
            logger.info(f"Extracting page {pdf_page.number + 1}")


            # 提取文字，组装成text型line
            real_lines = self.extract_page_text_mu(pdf_page)

            # 提取表格，组装成table型line
            real_lines = self.extract_page_tables_mu(pdf_page, real_lines)

            # 提取图片，组转成image型line
            real_lines = self.extract_page_images_mu(pdf_page, real_lines)

            # 组成page
            page = Page(
                lines=real_lines,
                bbox=(0, 0, int(pdf_page.rect.width), int(pdf_page.rect.height)),
                orig_num=pdf_page.number
            )
            self.pages.append(page)

        if self.debug_display:
            for display_page, page in zip(self.pdf_mu, self.pages):
                for line in page.lines:
                    draw_box(
                        display_page, line.x0, line.top, line.x1, line.bottom, line.type
                    )
            self.pdf_mu.save(self.debug_display_filepath)
            logger.info(f'Save debug display file to "{self.debug_display_filepath}"')



    @calculate_time
    def extract_page_text_mu(self, page: pymupdf.Page) -> List[Line]:
        """ """
        # 获取dict级别文字，不保留图片，且按照从上至下、从左至右
        # in TextPage.extractDICT, if sort=True, then blocks.sort(key=lambda b: (b["bbox"][3], b["bbox"][0]))
        # page_dict = page.get_text('dict', flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES, sort=True)
        # 不需要排序，不能保证跨block之间line的有序性
        page_dict = page.get_text(
            "dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        )

        # 去水印
        page_dict = self.remove_watermark_mu(page_dict)

        # 去非水平方向文字
        page_dict = self.remove_nonhori_text_mu(page_dict)

        lines = self.extract_page_text_lines_mu(page_dict)

        return lines

    @staticmethod
    def remove_watermark_mu(page_dict):
        """
        Remove watermark for text blocks.
        :param page_dict: return by Page.get_text(“dict”), {"width": xxx, "height": xxx, "blocks": [block1, block2, ...]}
        """
        blocks = page_dict["blocks"]
        tobe_deleted_blocks = []
        for block_i, block in enumerate(blocks):
            if block["type"] != 0:
                continue
            lines = block["lines"]
            tobe_deleted_lines = []
            for line_i, line in enumerate(lines):
                spans = line["spans"]
                hit = False
                for span in spans:
                    color = span["color"]
                    R = (color & 0xFF0000) >> 16
                    G = (color & 0x00FF00) >> 8
                    B = color & 0x0000FF
                    # 127 * 3 = 381
                    if (R + G + B) > 381 and (R == G == B):
                        hit = True
                        break
                    # if span['color'] != 0:
                    #     print(f'text: {span["text"]}, color: {span["color"]}')
                if hit:
                    tobe_deleted_lines.append(line_i)
                    continue
            for line_i in sorted(tobe_deleted_lines, reverse=True):
                lines.pop(line_i)
            if len(lines) == 0:
                tobe_deleted_blocks.append(block_i)

        for block_i in sorted(tobe_deleted_blocks, reverse=True):
            blocks.pop(block_i)

        return page_dict

    def remove_nonhori_text_mu(self, page_dict):
        """
        去除非水平方向的文字
        """
        tobe_deleted_blocks = []
        for block_i, block in enumerate(page_dict["blocks"]):
            tobe_deleted_lines = []
            for line_i, line in enumerate(block["lines"]):
                if line["wmode"] != 0:
                    logger.warning(f"Writing mode not 0, {pformat(line)}")
                # 与x轴夹角大于25度
                if line["dir"][0] < 0.9 or abs(line["dir"][1]) > 0.4:
                    logger.warning(
                        f'Writing direction non horizontal, to be deleted.({line["spans"][0]["text"]})'
                    )
                    tobe_deleted_lines.append(line_i)

            # 删除非水平line
            for line_i in sorted(tobe_deleted_lines, reverse=True):
                block["lines"].pop(line_i)
            # 记录因为删除非水平line导致的空block
            if len(block["lines"]) == 0:
                tobe_deleted_blocks.append(block_i)

        # 删除空block
        for block_i in sorted(tobe_deleted_blocks, reverse=True):
            page_dict["blocks"].pop(block_i)

        return page_dict

    def extract_page_text_lines_mu(self, page_dict) -> List[Line]:
        """
        提取文字，并整理成水平行。这里根据span进行水平方向排序
        """

        def merge_to_single_line(tobe_merged_lines):
            real_line_text = ""
            real_line_bbox = [-1, -1, -1, -1]

            # 调试打印
            # logger.debug(f'合并前的行：')
            # for line in tobe_merged_lines:
            #     for span in line['spans']:
            #         logger.debug(f'{span["text"]}, {span["bbox"]}')

            # 拉平所有span，根据x0排序
            all_spans = [span for line in tobe_merged_lines for span in line["spans"]]
            all_spans.sort(key=lambda span: span["bbox"][0])
            for span_i, span in enumerate(all_spans):
                if span_i == 0:
                    real_line_text = span["text"]
                    real_line_bbox = [*span["bbox"]]
                    prev_span = span
                    continue

                # 检测是否有span overlap
                if span["bbox"][0] - prev_span["bbox"][2] < xoverlap_threshold:
                    logger.warning(
                        f'检测到span overlap，left text: {prev_span["text"]}({prev_span["bbox"][0]}, {prev_span["bbox"][2]}), right text: {span["text"]}({span["bbox"][0]}, {span["bbox"][2]})'
                    )

                if span["bbox"][0] - real_line_bbox[2] > x_tolerance:
                    real_line_text += " " + span["text"]
                else:
                    real_line_text += span["text"]
                real_line_bbox[1] = min(real_line_bbox[1], span["bbox"][1])
                real_line_bbox[2] = span["bbox"][2]
                real_line_bbox[3] = max(real_line_bbox[3], span["bbox"][3])

            real_line = Line(real_line_text, *[int(a) for a in real_line_bbox])
            logger.debug(f"合并后的行：{real_line}")

            return real_line

        def check_new_line(y0, y1, prev_y0, prev_y1):
            # if y1 - prev_y1 > y_tolerance:
            #     return True

            # 判断前行的bottom和后行的top之间的关系，来确定是否同行
            if y0 > prev_y1:
                return True
            else:
                overlap_y = prev_y1 - y0
                ratio = overlap_y / min(y1 - y0, prev_y1 - prev_y0)
                logger.debug(f"上下行纵坐标重合度: {ratio}")
                # 把独立脚标加进来
                if ratio < yoverlap_ratio:
                    return True

            return False

        x_tolerance = 3

        xoverlap_threshold = -5
        yoverlap_ratio = 0.5

        real_lines = []
        blocks = page_dict["blocks"]
        prev_y0 = -1
        prev_y1 = -1
        tobe_merged_lines = []

        # 将所有在block里的line拉平后，排序，然后再合并同行
        flat_lines = [line for block in blocks for line in block["lines"]]
        flat_lines.sort(key=lambda line: line["bbox"][3])
        for line_i, line in enumerate(flat_lines):
            _, y0, _, y1 = line["bbox"]
            if line_i == 0:
                prev_y0 = y0
                prev_y1 = y1
                tobe_merged_lines = [line]
                continue

            line_text = "".join([a["text"] for a in line["spans"]])
            if check_new_line(y0, y1, prev_y0, prev_y1):
                logger.debug("合并旧行...")
                real_line = merge_to_single_line(tobe_merged_lines)
                real_lines.append(real_line)
                tobe_merged_lines = [line]
                logger.debug(f'新行开始：{line_text}, {line["bbox"]}')
            else:
                tobe_merged_lines.append(line)
                logger.debug(f'已追加至旧行：{line_text}, {line["bbox"]}')
            prev_y0 = y0
            prev_y1 = y1



        if len(tobe_merged_lines) != 0:
            real_line = merge_to_single_line(tobe_merged_lines)
            real_lines.append(real_line)

        return real_lines

    @calculate_time
    def extract_page_tables_mu(
        self, page: pymupdf.Page, lines: List[Line]
    ) -> List[Line]:
        """
        提取表格并正确定位到Lines里
        """
        # lines_strict去除不可见表格
        table_finder = page.find_tables(strategy="lines_strict")

        if len(table_finder.tables) != 0:

            table_texts = []
            table_boundaries = []
            for table in table_finder.tables:
                table_texts.append(table.extract())
                table_boundaries.append([int(a) for a in table.bbox])

            lines = restore_table(table_texts, table_boundaries, lines)

        return lines

    @calculate_time
    def extract_page_images_mu(
        self, page: pymupdf.Page, lines: List[Line]
    ) -> List[Line]:
        """
        提取图片信息，并正确定位到lines里
        """
        # 清理伪图
        page.clean_contents()

        images_info = page.get_images()
        logger.warning(f"Found {len(images_info)} image within page...")
        for image_info in images_info:
            # clean之后应该不会有mask图被返回
            logger.debug(f"{image_info}")
            xref = image_info[0]
            smask = image_info[1]
            bboxs = page.get_image_rects(xref)
            if len(bboxs) == 0:
                logger.warning(f"Got a bad image, xref: {xref}")
                continue
            # 有可能出现一张图片出现在同一页的多个地方，这种一般是低质图片，仅取图片在当前页面出现的第一个位置
            bbox = [
                int(bboxs[0].x0),
                int(bboxs[0].y0),
                int(bboxs[0].x1),
                int(bboxs[0].y1),
            ]
            if not check_image_valid(bbox, list(page.rect)):
                logger.warning(
                    f"Got a bad image, xref: {xref}, bbox: {bbox}, page bound: {list(page.rect)}"
                )
                continue

            filename = self.save_page_image(page, xref, smask)
            if filename:
                lines = restore_image(bbox, lines, self.image_location, filename)

        return lines





    @calculate_time
    def remove_chars(self):
        """ """
        for page in self.pages:
            for line in page.lines:
                line.text = remove_garbage_char(line.text)
                # 去除行前行后的白空格
                line.text = line.text.strip()
                # text型的line
                if line.type == "text":
                    line.text = convert_whitespace(line.text)
                # table型line
                if line.type == "table":
                    line.text = re.sub(r"[ \t]", "", line.text)

    @calculate_time
    def extract_parts_paras(self):
        """ """
        self.extract_inner_outlines()

        # 使用融合方式
        restore_part_regex_stack(self.pages, inner_outlines=self.inner_outlines)
        restore_paragraph2(self.pages)
        self.parts = pages_to_parts(self.pages)



    @calculate_time
    def extract_inner_outlines(self):
        # 通过PyMuPDF抽取目录信息
        inner_outlines_pymupdf = []

        # 复用已经打开的文档对象，避免重复打开同一个文件
        if self.pdf_mu is None:
            logger.warning("PDF文档未打开，无法提取目录信息")
            self.inner_outlines = []
            return

        try:
            toc = self.pdf_mu.get_toc()
            for level, title, _ in toc:
                # 转换成干净字符
                title = title.strip()
                title = convert_whitespace(title)
                inner_outlines_pymupdf.append([level, title])
        except Exception as e:
            logger.error(f"提取目录信息失败: {e}")
            inner_outlines_pymupdf = []

        self.inner_outlines = inner_outlines_pymupdf

        if len(self.inner_outlines) == 0:
            logger.info("未检测到内部目录！")
        else:
            logger.debug(f"检测到内部目录：{pformat(self.inner_outlines)}")



    @staticmethod
    def remove_watermark_pp(page: pdfplumber.page.Page):
        """
        0x919191, 9539985, 145-145-145
        0x999999, 10066329, 153-153-153
        0xFFFFFF, 16777215, 255-255-255
        RGB分量相同，且大于0.5，也就是较浅的灰色，认为是水印，正常的彩色字体需要保留
        目前支持去除如下的水印，
        pdf.chars['text'], pdf.chars['non_stroking_color'], pdf.chars['stroking_color']
        王, (0.6, 0.6, 0.6), None
        树, (0.6, 0.6, 0.6), None
        峰, (0.6, 0.6, 0.6), None
        """
        # 纯图片型pdf没有char
        if "char" not in page.objects:
            return
        new_page_chars = list(
            filter(
                lambda page_char: (page_char["non_stroking_color"] is None)
                or (sum(page_char["non_stroking_color"]) < 1.5)
                or (
                    page_char["non_stroking_color"][0]
                    != page_char["non_stroking_color"][1]
                )
                or (
                    page_char["non_stroking_color"][0]
                    != page_char["non_stroking_color"][2]
                ),
                page.objects["char"],
            )
        )
        # 此后在extract_text/extract_text_lines等可得到去水印后的文字
        page.objects["char"] = new_page_chars



    @calculate_time
    def remove_lines(self):
        self.pages = remove_empty_line(self.pages)
        self.pages = remove_header_footer_line(self.pages)
        self.pages = remove_attachment_line(self.pages)
        self.pages = remove_useless_line(self.pages)
        if self.remove_formula:
            self.pages = remove_formula_line(self.pages)

    def remove_pages(self):
        """
        去掉不需要的整页
        """
        self.pages = remove_contents_page(self.pages)
        self.pages = remove_empty_page(self.pages)

    @calculate_time
    def remove_paras(self):
        """
        去除不需要的整个段落
        """
        self.parts = remove_empty_para(self.parts)

    def remove_parts(self):
        """
        去除不需要的整个章节
        """
        self.parts = remove_empty_part(self.parts)

    def high_quality_low(self):
        """
        根据质检标准文档，变成高质量语料，成段、成章之前
        """
        # TODO

        # 清除空行
        self.pages = remove_empty_line(self.pages)
        # 清除空页
        self.pages = remove_empty_page(self.pages)

    def export_to_json(self, output_dir, task_id: str = None, **kwargs):
        """
        按照section字段进行转换，输出为json文件
        """
        enable_image_caption = kwargs.get('enable_image_caption', False)
        section_id = 1
        sections = []
        for part in self.parts:
            section_content = "\n".join(part.paras)
            section = Section(
                section_id=section_id,
                section_title=part.title,
                section_content=section_content,
                title_level=part.title_level,
                page_num=part.page_num,
                text_bbox=part.text_bbox,
                related_images=part.related_images,
                details=part.details
            )
            section_id += 1
            sections.append(asdict(section))

        json_dict = {
            "data_type": self.filepath.suffix.lstrip('.').lower(),
            "id": IdWorker(1, 2, 0).get_id(),
            "title": self.filepath.stem,
            "content": sections,
        }
        json_data = json.dumps(json_dict, indent=4, ensure_ascii=False)

        self.ensure_output_dir(output_dir)
        json_filepath = Path(output_dir) / f"{self.filepath.stem}.json"
        with open(json_filepath, "w", encoding="utf-8") as json_file:
            json_file.write(json_data)

        # 处理图片（如果启用了图片描述功能且提供了task_id）
        if task_id and enable_image_caption:
            logger.info(f"开始处理图片描述，任务ID: {task_id}, 输出目录: {output_dir}")
            json_filepath = self.process_images_in_json(str(json_filepath), task_id, enable_image_caption, output_dir)
            logger.info(f"图片描述处理完成，JSON文件: {json_filepath}")
        else:
            logger.info(f"跳过图片处理 - task_id: {task_id}, enable_image_caption: {enable_image_caption}")

        return str(json_filepath)

    def export_to_md(self, output_dir) -> str:
        self.ensure_output_dir(output_dir)
        md_filepath = Path(output_dir) / f"{self.filepath.stem}.md"
        with open(md_filepath, "w", encoding="utf-8") as md_file:
            for part in self.parts:
                if len(part.title) != 0:
                    t_level = part.title_level * "#"
                    md_file.write(t_level + " " + part.title + "\n\n")
                if len(part.paras) != 0:
                    md_file.write("\n\n".join(part.paras) + "\n\n")

        return str(md_filepath)



    # @calculate_time
    def save_page_image(self, page: pymupdf.Page, xref: int, smask: int):
        """ """
        dimlimit = 10  # each image side must be greater than this
        rel_ratio = 0.01  # image : pixmap size ratio must be larger than this (x%)


        try:
            imgdict = self.pdf_mu.extract_image(xref)
        except pymupdf.mupdf.FzErrorFormat:
            logger.error(f"{traceback.format_exc()}")
            return None

        width = imgdict["width"]
        height = imgdict["height"]
        page_width = page.rect.width
        page_height = page.rect.height

        if (
            min(width, height) < dimlimit
            or width * height < page_width * page_height * rel_ratio
        ):
            self.img_lcnt += 1
            return None

        if smask > 0:
            maskdict = self.pdf_mu.extract_image(smask)
            try:
                pix1 = pymupdf.Pixmap(imgdict["image"])
                mask = pymupdf.Pixmap(maskdict["image"])
                pix = pymupdf.Pixmap(pix1, mask)
            except Exception as e:
                logger.error(e)
                imgdict.pop("image")
                maskdict.pop("image")
                logger.error(f"pix1 image: {imgdict}, mask image: {maskdict}")
                self.img_wcnt += 1
                return ""
            # 如果图片的颜色空间不支持 PNG，则写入二进制文件
            if pix is not None and pix.colorspace.n > 3:  # 3 表示 RGB
                filename = f'{xref}.{imgdict["ext"]}'
                filepath = Path(self.temp_image_dir) / filename
                filepath.write_bytes(imgdict["image"])
                self.img_ocnt += 1
            else:
                filename = f"{xref}.png"
                filepath = str(Path(self.temp_image_dir) / filename)
                pix.save(filepath)
                self.img_ocnt += 1
        else:
            filename = f'{xref}.{imgdict["ext"]}'
            filepath = Path(self.temp_image_dir) / filename
            filepath.write_bytes(imgdict["image"])
            self.img_ocnt += 1



        return filename

    def save_image(self, output_dir) -> None:
        image_dir = Path(output_dir) / "image"
        image_dir.mkdir(exist_ok=True, parents=True)
        for filepath in Path(self.temp_image_dir).iterdir():
            shutil.copy2(filepath, image_dir / filepath.name)
        shutil.rmtree(self.temp_image_dir)
        logger.info(
            f"Extract {self.img_ocnt} images, found {self.img_lcnt} low quality images, {self.img_wcnt} wrong images"
        )

    @calculate_time
    def save_image_standalone(self, output_dir) -> None:
        """
        Save the images in the output directory.
        """
        dimlimit = 10  # each image side must be greater than this
        rel_ratio = 0.01  # image : pixmap size ratio must be larger than this (x%)


        images_dir = Path(output_dir) / "image"
        images_dir.mkdir(exist_ok=True, parents=True)

        # 复用已经打开的文档对象，避免重复打开同一个文件
        if self.pdf_mu is None:
            logger.warning("PDF文档未打开，无法提取图片")
            return

        doc = self.pdf_mu
        page_widths = []
        page_heights = []
        for page in doc:
            page_widths.append(page.rect.width)
            page_heights.append(page.rect.height)
        avg_page_width = sum(page_widths) / len(page_widths)
        avg_page_height = sum(page_heights) / len(page_heights)
        lenXREF = doc.xref_length()  # PDF object count - do not use entry 0!
        logger.info(
            f"PDF: {self.filepath.name}, pages: {len(doc)}, objects: {lenXREF - 1}, avg page width: {avg_page_width}, avg page height: {avg_page_height}"
        )
        img_icnt = 0
        img_lcnt = 0
        img_ocnt = 0
        smasks = set()
        for xref in range(1, lenXREF):
            try:
                if doc.xref_get_key(xref, "Subtype")[1] != "/Image":
                    continue
            except Exception:
                logger.warning(f"XObject {xref} not found")
                continue

            imgdict = doc.extract_image(xref)
            if not imgdict:  # not an image
                continue

            img_icnt += 1  # increase read images counter

            width = imgdict["width"]
            height = imgdict["height"]

            if (
                min(width, height) < dimlimit
                or width * height < avg_page_width * avg_page_height * rel_ratio
            ):
                img_lcnt += 1
                continue

            smask = imgdict["smask"]
            if smask > 0:
                smasks.add(smask)
                maskdict = doc.extract_image(smask)
                try:
                    pix1 = pymupdf.Pixmap(imgdict["image"])
                    mask = pymupdf.Pixmap(maskdict["image"])
                    pix = pymupdf.Pixmap(pix1, mask)
                except Exception as e:
                    logger.error(e)
                    imgdict.pop("image")
                    maskdict.pop("image")
                    logger.error(f"pix1 image: {imgdict}, mask image: {maskdict}")
                    continue
                filename = f"{xref}.png"
                filepath = str(images_dir / filename)
                pix.save(filepath)
            else:
                filename = f'{xref}.{imgdict["ext"]}'
                filepath = images_dir / filename
                filepath.write_bytes(imgdict["image"])

            # now we have an image worthwhile dealing with
            img_ocnt += 1

        # remove smask image
        removed = 0
        for smask in smasks:
            for filepath in images_dir.glob(f"{smask}*"):
                filepath.unlink()
                removed += 1

        logger.info(
            f"Found {img_icnt} images, low quality {img_lcnt} images, "
            f"{len(smasks)} mask images, extract {img_ocnt - removed} images."
        )


    def is_scanned_pdf(self):
        """
        判断pdf是否为扫描版
        """
        # 检查文档是否已经打开
        document_was_open = self.pdf_mu is not None

        if not document_was_open:
            self.open_document()

        try:
            for pdf_page in self.pdf_mu:
                # 提取文字，组装成text型line
                real_lines = self.extract_page_text_mu(pdf_page)
                if len(real_lines) != 0:
                    return False
            return True
        finally:
            # 只有在方法开始时文档未打开的情况下才关闭文档
            if not document_was_open:
                self.close_document()


    @calculate_time
    def clean(self):
        self.open_document()

        self.extract_pages_mu()

        self.remove_chars()

        # self.remove_lines()

        # self.remove_pages()

        if self.high_quality:
            self.high_quality_low()

        self.extract_parts_paras()

        self.remove_paras()

        self.remove_parts()

        if self.high_quality:
            self.parts = high_quality_process(
                self.parts, high_quality_process_list=self.high_quality_process_list
            )

        self.close_document()

