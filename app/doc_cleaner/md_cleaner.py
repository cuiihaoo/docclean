import json
import re
from pathlib import Path
from typing import Dict, Optional, List
from dataclasses import asdict

from .element import Part
from .section import Section
from .high_quality import high_quality_process
from .snowflake import IdWorker
from .base_cleaner import BaseCleaner


class MDCleaner(BaseCleaner):
    def __init__(
        self, filepath, high_quality_process_list: Optional[List] = None
    ) -> None:
        super().__init__(filepath)
        self.parts: List[Part] = []
        self.mark_text = ''
        self.content = {}
        if high_quality_process_list is None:
            high_quality_process_list = []
        self.high_quality_process_list = high_quality_process_list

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

    def save_image(self, output_dir) -> None:
        pass

    def export_to_json(self, output_dir, task_id: str = None, **kwargs):
        """
        按照section字段进行转换，输出为json文件
        """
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
                related_images=part.related_images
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

        # MD文件通常不包含需要处理的图片，跳过图片处理

        return str(json_filepath)

    def clean(self) -> None:
        # open
        with open(self.filepath, "r",encoding='utf-8') as file:
            lines = file.readlines()

        title_pattern = re.compile(r"^(#{1,6}) (.+)$")
        cur_part = Part()
        parts = []
        for line_i, line in enumerate(lines):
            # 检测标题
            match = title_pattern.search(line)
            if match is not None:
                title_sign = match.group(1)
                title_text = match.group(2)
                if cur_part.is_empty():
                    cur_part.title = title_text
                    cur_part.title_level = len(title_sign)
                else:
                    parts.append(cur_part)
                    cur_part = Part(title=title_text, title_level=len(title_sign))
                continue

            if not cur_part.paras:
                cur_part.paras.append(line)
            else:
                if lines[line_i-1] == '\n':
                    cur_part.paras.append(line)
                else:
                    cur_part.paras[-1] += line
        if not cur_part.is_empty():
            parts.append(cur_part)

        parts = high_quality_process(
            parts, high_quality_process_list=self.high_quality_process_list
        )
        self.parts = parts

        return False
