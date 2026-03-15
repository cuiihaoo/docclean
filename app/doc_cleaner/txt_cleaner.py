import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .element import Part
from .high_quality import high_quality_process
from .section import Section
from .snowflake import IdWorker
from .base_cleaner import BaseCleaner


class TXTCleaner(BaseCleaner):
    def __init__(
        self, filepath, high_quality_process_list: Optional[List] = None
    ) -> None:
        super().__init__(filepath)
        self.text_lines = None
        self.content = ""
        if high_quality_process_list is None:
            high_quality_process_list = []
        self.high_quality_process_list = high_quality_process_list

    def extract_text(self) -> None:
        encodings = ['utf-8', 'utf-16', 'gbk']
        for encoding in encodings:
            try:
                with open(self.filepath, "r", encoding=encoding) as file:
                    self.text_lines = file.readlines()
                    break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f"无法用以下编码读取文件 {self.filepath}: {', '.join(encodings)}")

    def export_to_md(self, output_dir) -> str:
        self.ensure_output_dir(output_dir)
        md_filepath = Path(output_dir) / f"{self.filepath.stem}.md"
        with open(md_filepath, "w", encoding="utf-8") as md_file:
            for text in self.text_lines:
                md_file.write(text)

        return str(md_filepath)

    def export_to_json(self, output_dir, task_id: str = None, **kwargs):
        section_id = 1
        sections = []
        section_content = self.content

        section = Section(
            section_id=section_id,
            section_content=section_content,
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

        # TXT文件不包含图片，跳过图片处理

        return str(json_filepath)

    def save_image(self, output_dir) -> None:
        pass

    def clean(self) -> None:
        self.extract_text()
        parts = [Part(paras=self.text_lines)]
        parts = high_quality_process(
            parts,
            high_quality_process_list=self.high_quality_process_list,
        )
        self.content = "".join(parts[0].paras)

        return False
