from dataclasses import dataclass
from typing import List, Union


@dataclass
class Section:
    section_id: Union[int, str] = -1
    section_title: str = ""
    section_content: str = ""
    title_level: Union[int, str] = ""
    page_num: List[int] = ([],)
    text_bbox: List[List[int]] = ([],)
    related_images: List[List[str]] = ([],)
    details: dict = None
